"""Explanations of why a trend is moving, with citations to collected evidence.

With ANTHROPIC_API_KEY (or GEMINI_API_KEY) set, a model writes 2-3 sentences from
the numbered evidence and cites it as [1], [2]... Citations that point at nothing
are removed, and a reply with no valid citation is rejected. Without a key, a
plain evidence summary is written instead and labelled as such, so the dashboard
never presents unsourced text as analysis.

Explanations are cached: a trend is only re-explained when its evidence changes.
"""
from dataclasses import dataclass
import hashlib
import logging
import re
import time
import httpx
from sqlmodel import Session, select
from . import config
from .models import SourceItem, Trend, TrendItemLink

log = logging.getLogger("upstream.explain")
EVIDENCE_LIMIT = 8
SUMMARY_MODEL = "evidence-summary"
_CITE = re.compile(r"\[(\d+)\]")

PROMPT_VERSION = 3   # bump when the prompt changes, so cached explanations are rewritten

PROMPT = """You are the analyst for UPSTREAM, a technology trend tracker.
Topic: {name} ({category})
Activity: {mentions} mentions in the last 7 days, across {sources}.
Week-over-week change: {growth}

Evidence (numbered):
{evidence}

In 2-3 plain sentences, explain what is happening in this topic, using ONLY the evidence above.
The mention counts and the change are already shown next to your text: do not repeat them, and start
with what is happening. Cite each claim with the one or two evidence numbers that support it, one number
per bracket, like [2] or [2][5]. Cite only evidence numbers, never anything else in brackets.
Describe momentum only as the week-over-week change above supports: do not call the topic surging,
booming, rapidly growing or declining unless that figure says so. Do not invent facts, names or numbers
that are not in the evidence. If the evidence is thin or mixed, say so. Reply with the sentences only."""


class QuotaExhausted(Exception):
    """The model provider refused for quota or rate reasons; stop calling it this run."""


@dataclass
class Explanation:
    text: str
    item_ids: list[int]
    model: str


def evidence_for(session: Session, trend: Trend) -> list[SourceItem]:
    """The most engaged items, taken from each source in turn.

    Engagement isn't comparable across sources (GitHub stars dwarf HN points, arXiv
    has none), so a plain sort would only ever show one source.
    """
    base = (select(SourceItem).join(TrendItemLink, TrendItemLink.item_id == SourceItem.id)
            .where(TrendItemLink.trend_id == trend.id, SourceItem.is_demo == False))  # noqa: E712
    sources = session.exec(base.with_only_columns(SourceItem.source).distinct()).all()
    by_source = {
        src: list(session.exec(base.where(SourceItem.source == src)
                               .order_by(SourceItem.engagement.desc(), SourceItem.published_at.desc(), SourceItem.id)
                               .limit(EVIDENCE_LIMIT)).all())
        for src in sources
    }
    queues = sorted((q for q in by_source.values() if q), key=lambda q: (-q[0].engagement, q[0].source))
    picked: list[SourceItem] = []
    while len(picked) < EVIDENCE_LIMIT and any(queues):
        for queue in queues:
            if queue and len(picked) < EVIDENCE_LIMIT:
                picked.append(queue.pop(0))
    return picked


def evidence_key(items: list[SourceItem], model: str) -> str:
    raw = f"{model}|v{PROMPT_VERSION}|" + ",".join(i.external_id for i in items)   # stable across databases
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _numbered(items: list[SourceItem]) -> str:
    lines = []
    for n, item in enumerate(items, 1):
        detail = f" — {item.summary[:240]}" if item.summary else ""
        lines.append(f"[{n}] ({item.source}) {item.title}{detail}")
    return "\n".join(lines)


_GROUP = re.compile(r"\[(\s*\d+\s*(?:(?:,|;|–|-|and)\s*\d+\s*)+)\]")


def _split_groups(text: str) -> str:
    """Rewrite grouped citations ([1, 3], [2-4], [1 and 5]) as single ones ([1][3], [2][3][4], [1][5])."""
    def expand(match):
        numbers: list[int] = []
        for part in re.split(r"\s*(?:,|;|and)\s*", match.group(1).strip()):
            bounds = re.split(r"\s*[–-]\s*", part)
            if len(bounds) == 2 and bounds[0].isdigit() and bounds[1].isdigit() and int(bounds[1]) < 100 and 0 < int(bounds[1]) - int(bounds[0]) < 10:
                numbers.extend(range(int(bounds[0]), int(bounds[1]) + 1))
            elif part.isdigit() and int(part) < 100:
                numbers.append(int(part))
            else:
                return match.group(0)   # not a citation group (a year range, say): leave it alone
        return "".join(f"[{n}]" for n in numbers)
    return _GROUP.sub(expand, text)


_NON_NUMERIC_CITE = re.compile(r"\s*\[(?![\d,;\s–-]+\])[^\[\]\n]{1,40}\]")
_RUN = re.compile(r"(?:\[\d+\]){4,}")
MAX_RUN = 3


def clean_citations(text: str, count: int) -> str | None:
    """Normalise citations, drop invalid ones, and reject text that cites nothing valid.

    Grouped citations are split; bracketed non-citations the model invents ("[topic data]")
    are removed; a run of more than MAX_RUN citations is trimmed to its first MAX_RUN.
    """
    text = _split_groups(text)
    text = _NON_NUMERIC_CITE.sub("", text)
    text = _RUN.sub(lambda m: "".join(re.findall(r"\[\d+\]", m.group(0))[:MAX_RUN]), text)
    valid = [int(n) for n in _CITE.findall(text) if 1 <= int(n) <= count]
    if not valid:
        return None
    text = _CITE.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= count else "", text)
    return re.sub(r"\s+([.,;])", r"\1", re.sub(r"\s{2,}", " ", text)).strip()


def summarise_without_ai(trend: Trend, items: list[SourceItem]) -> str:
    sources = sorted({i.source for i in items})
    lead = items[0]
    across = f"across {trend.source_count} source type{'s' if trend.source_count != 1 else ''}"
    parts = [f"{trend.mentions} mentions this week {across}; the evidence below, from the last three weeks, "
             f"comes from {', '.join(sources)}."]
    parts.append(f"The most engaged item is “{lead.title}” [1].")
    if len(items) > 1:
        parts.append(f"Also notable: “{items[1].title}” [2].")
    return " ".join(parts)


def _ask_anthropic(client: httpx.Client, prompt: str) -> str:
    response = client.post("https://api.anthropic.com/v1/messages", headers={
        "x-api-key": config.anthropic_key(), "anthropic-version": "2023-06-01", "content-type": "application/json",
    }, json={"model": config.anthropic_model(), "max_tokens": 400, "messages": [{"role": "user", "content": prompt}]})
    if response.status_code in (402, 429):
        raise QuotaExhausted("Anthropic credit or rate limit reached")
    response.raise_for_status()
    return "".join(block.get("text", "") for block in response.json().get("content", []))


_last_gemini_call = 0.0


def _ask_gemini(client: httpx.Client, prompt: str) -> str:
    global _last_gemini_call
    wait = config.gemini_min_interval() - (time.monotonic() - _last_gemini_call)
    if wait > 0:
        time.sleep(wait)
    _last_gemini_call = time.monotonic()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.gemini_model()}:generateContent"
    response = client.post(url, headers={"x-goog-api-key": config.gemini_key()},
                           json={"contents": [{"parts": [{"text": prompt}]}]})
    if response.status_code == 429:
        raise QuotaExhausted("Gemini quota or rate limit reached")
    response.raise_for_status()
    candidates = response.json().get("candidates") or [{}]
    return "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))


def _growth_text(trend: Trend) -> str:
    if not (trend.compared_mentions or trend.previous_mentions):
        return "not enough history yet to compare weeks (say nothing about growth)"
    sign = "+" if trend.change_percent >= 0 else ""
    return (f"{sign}{trend.change_percent}% ({trend.compared_mentions} vs {trend.previous_mentions} mentions "
            f"in sources with two weeks of history)")


def current_model() -> str:
    if config.anthropic_key():
        return config.anthropic_model()
    if config.gemini_key():
        return config.gemini_model()
    return SUMMARY_MODEL


def explain_trend(client: httpx.Client, trend: Trend, items: list[SourceItem]) -> Explanation:
    model = current_model()
    if model != SUMMARY_MODEL:
        prompt = PROMPT.format(name=trend.name, category=trend.category, mentions=trend.mentions,
                               sources=", ".join(sorted({i.source for i in items})),
                               growth=_growth_text(trend), evidence=_numbered(items))
        try:
            reply = _ask_anthropic(client, prompt) if config.anthropic_key() else _ask_gemini(client, prompt)
            text = clean_citations(reply.strip(), len(items))
            if text:
                return Explanation(text, [i.id for i in items], model)
            log.warning("explanation for %s had no valid citations; using evidence summary", trend.slug)
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500:   # bad key, unknown model, no access: same for every call
                raise QuotaExhausted(f"model provider refused ({exc.response.status_code})") from exc
            log.warning("explanation for %s failed (%s); using evidence summary", trend.slug, exc)
        except httpx.HTTPError as exc:
            log.warning("explanation for %s failed (%s); using evidence summary", trend.slug, exc)
    return Explanation(summarise_without_ai(trend, items), [i.id for i in items], SUMMARY_MODEL)


def explain_trends(session: Session, client: httpx.Client) -> int:
    """Explain the top trends whose evidence changed. Returns how many were (re)written."""
    trends = session.exec(
        select(Trend).where(Trend.mentions > 0, Trend.is_demo == False)  # noqa: E712
        .order_by(Trend.momentum.desc()).limit(config.explain_top_n())
    ).all()
    model = current_model()
    written = 0
    quota_hit = False
    for trend in trends:
        items = evidence_for(session, trend)
        if not items:
            continue
        key = evidence_key(items, model)
        if key == trend.explanation_key:
            continue
        if quota_hit or model == SUMMARY_MODEL:
            result = Explanation(summarise_without_ai(trend, items), [i.id for i in items], SUMMARY_MODEL)
        else:
            try:
                result = explain_trend(client, trend, items)
            except QuotaExhausted as exc:
                log.warning("%s; no more model calls this run", exc)
                quota_hit = True
                result = Explanation(summarise_without_ai(trend, items), [i.id for i in items], SUMMARY_MODEL)
        if quota_hit and trend.explanation and trend.explanation_model != SUMMARY_MODEL:
            continue   # keep the existing model-written explanation; retry next run
        trend.explanation = result.text
        trend.explanation_item_ids = ",".join(map(str, result.item_ids))
        trend.explanation_model = result.model
        trend.explanation_key = evidence_key(items, result.model)
        written += 1
    session.commit()
    return written
