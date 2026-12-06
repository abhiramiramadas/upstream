"""Discover rising phrases that no topic covers yet.

Words and two-word phrases are counted in item headlines (titles, and for GitHub
the description rather than the repo path). A phrase is a discovery when, this
week versus last, it appears in at least MIN_ITEMS items from at least two source
types, has at least tripled, is not so common that it's generic, and isn't
already matched by a topic. It's a cheap, transparent first pass at the
"topics nobody put on the list" problem; embedding-based clustering can follow.
"""
from collections import defaultdict
from datetime import datetime, timedelta
import math
import re
from sqlmodel import Session, delete, select
from .models import Discovery, SourceItem, utcnow
from .scoring import MIN_COVERAGE, WINDOW_DAYS
from .topics import match_topics

MIN_ITEMS = 6
MIN_RATIO = 3.0          # two-word phrases
MIN_RATIO_WORD = 5.0     # single words are noisier, so they need a bigger jump
GROUP_OVERLAP = 0.35     # phrases sharing this share of items describe the same story
STEM = 7                 # single words sharing their first 7 letters (cryptography/cryptographic) are one
MAX_SHARE = 0.015        # in more than 1.5% of all items (and 50+): too generic to be a discovery
MIN_GENERIC = 50
MAX_RESULTS = 12

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before being below between both
but by can could did do does doing down during each few for from further had has have having he her here hers him his
how i if in into is it its itself just me more most my no nor not now of off on once only or other our out over own
same she should so some such than that the their them then there these they this those through to too under until up
very was we were what when where which while who whom why will with would you your yours via vs versus using use used
new show ask tell hn launch launches launched introducing introduce announcing announces open source free first best
better make makes made way ways how-to guide toward towards based approach approaches method methods study analysis
paper results result model models data system systems learning framework frameworks tool tools app apps build built
building one two three year years day days time today week weeks large small high low fast faster simple full end
real world work works working get gets got need needs see let lets like just still even much many every within without
across among over under up down out off again around towards upon per can't don't won't it's i'm you're what's
ai llm llms api apis sdk cli gui ui ux os pc gpu cpu ram ssd usb pdf html css json yaml sql url http https
""".split())

_TOKEN = re.compile(r"[a-z0-9][a-z0-9+#.\-]*[a-z0-9+#]|[a-z]")


def headline(item: SourceItem) -> str:
    title = item.title
    if item.source in ("GitHub", "Hugging Face") and " — " in title:
        title = title.split(" — ", 1)[1]        # the description, not owner/repo
    return title.lower()


def terms(text: str) -> set[str]:
    words = [w for w in _TOKEN.findall(text)]
    out: set[str] = set()
    for i, w in enumerate(words):
        if w not in STOPWORDS and len(w) >= 3 and re.search(r"[a-z]", w):
            out.add(w)
        if i + 1 < len(words):
            a, b = w, words[i + 1]
            if a not in STOPWORDS and b not in STOPWORDS and re.search(r"[a-z]", a + b) and len(a + b) >= 6:
                out.add(f"{a} {b}")
    return out


_TITLE_START = re.compile(r"(^|[:—–\-|]\s+|\.\s+)$")


def looks_like_name(term: str, hits: list[SourceItem]) -> bool:
    """True when the word is written like a name: capitalised mid-sentence (Laravel, Buffett)
    or in capitals (NSA) in most Hacker News and GitHub titles where it appears.

    arXiv and many feeds capitalise Every Word, and a title's first word is capitalised
    anyway, so neither says anything; both are skipped. Needs 2+ informative uses, 60%+ named.
    """
    named = informative = 0
    pattern = re.compile(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", re.IGNORECASE)
    for item in hits:
        if item.source not in ("Hacker News", "GitHub"):
            continue
        title = item.title.split(" — ", 1)[1] if item.source in ("GitHub", "Hugging Face") and " — " in item.title else item.title
        for m in pattern.finditer(title):
            word = m.group(0)
            if word.isupper() and len(word) >= 2:
                named += 1
                informative += 1
                break
            if _TITLE_START.search(title[:m.start()]):
                continue
            informative += 1
            named += word[0].isupper()
            break
    return informative >= 2 and named >= 0.6 * informative


def display_form(term: str, hits: list[SourceItem]) -> str:
    """How the phrase is most often written in titles (NSA, CEO Jensen, post-quantum cryptography).
    arXiv Title Case is skipped; a form found mid-sentence beats one forced by title position."""
    pattern = re.compile(r"(?<![\w-])" + re.escape(term).replace(r"\ ", r"\s+") + r"(?![\w-])", re.IGNORECASE)
    counts: dict[str, float] = defaultdict(float)
    for item in hits:
        if item.source == "arXiv":
            continue
        title = item.title.split(" — ", 1)[1] if item.source in ("GitHub", "Hugging Face") and " — " in item.title else item.title
        for m in pattern.finditer(title):
            counts[re.sub(r"\s+", " ", m.group(0))] += 0.3 if _TITLE_START.search(title[:m.start()]) else 1.0
    return max(counts, key=lambda k: (counts[k], k != k.lower())) if counts else term


def comparable_sources(session: Session, now: datetime) -> set[str]:
    """Sources with enough data in the previous week to compare against."""
    from sqlalchemy import func
    window = timedelta(days=WINDOW_DAYS)
    earliest = session.exec(select(SourceItem.source, func.min(SourceItem.published_at))
                            .where(SourceItem.is_demo == False).group_by(SourceItem.source)).all()  # noqa: E712
    return {s for s, e in earliest if (now - window) - max(e, now - 2 * window) >= MIN_COVERAGE}


def discover(session: Session, now: datetime | None = None) -> list[Discovery]:
    now = now or utcnow()
    window = timedelta(days=WINDOW_DAYS)
    items = session.exec(select(SourceItem).where(SourceItem.published_at > now - 2 * window,
                                                  SourceItem.published_at <= now,
                                                  SourceItem.is_demo == False)).all()  # noqa: E712
    session.exec(delete(Discovery))
    if not items:
        session.commit()
        return []
    comparable = comparable_sources(session, now)

    cur: dict[str, list[SourceItem]] = defaultdict(list)
    prev: dict[str, set[int]] = defaultdict(set)
    doc_freq: dict[str, int] = defaultdict(int)
    for item in items:
        found = terms(headline(item))
        for t in found:
            doc_freq[t] += 1
        if item.source not in comparable:
            continue
        bucket_current = item.published_at > now - window
        for t in found:
            if bucket_current:
                cur[t].append(item)
            else:
                prev[t].add(item.id)

    total = len(items)
    candidates = []
    for term, hits in cur.items():
        n, p = len(hits), len(prev.get(term, ()))
        sources = {i.source for i in hits}
        ratio = MIN_RATIO if " " in term else MIN_RATIO_WORD
        if n < MIN_ITEMS or len(sources) < 2 or (n + 1) / (p + 1) < ratio:
            continue
        if " " not in term and not re.search(r"[\d\-+#.]", term) and not looks_like_name(term, hits):
            continue   # lone ordinary words (daily, reader, router) are rarely news
        if (doc_freq[term] > MIN_GENERIC and doc_freq[term] / total > MAX_SHARE) or match_topics(term):
            continue
        candidates.append(((n - p) * math.log1p(n), term, hits))
    candidates.sort(key=lambda c: (-c[0], c[1]))

    # Group phrases that are one story: they share items, or are forms of the same word.
    # Pairwise links, then connected components, so A~B and B~C put A, B, C together.
    ids = [{i.id for i in hits} for _, _, hits in candidates]
    parent = list(range(len(candidates)))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a in range(len(candidates)):
        for b in range(a + 1, len(candidates)):
            ta, tb = candidates[a][1], candidates[b][1]
            same_word = " " not in ta and " " not in tb and len(ta) >= STEM and ta[:STEM] == tb[:STEM]
            overlap = len(ids[a] & ids[b]) / min(len(ids[a]), len(ids[b]))
            if same_word or overlap >= GROUP_OVERLAP:
                parent[root(b)] = root(a)

    grouped: dict[int, list[int]] = defaultdict(list)
    for idx in range(len(candidates)):
        grouped[root(idx)].append(idx)
    groups = []
    for members in grouped.values():
        items_by_id = {i.id: i for m in members for i in candidates[m][2]}
        groups.append({
            "score": max(candidates[m][0] for m in members) + 0.1 * sum(candidates[m][0] for m in members),
            "members": [(candidates[m][1], len(ids[m])) for m in members],
            "items": items_by_id,
            "prev": set().union(*(prev.get(candidates[m][1], set()) for m in members)),
        })
    groups.sort(key=lambda g: -g["score"])

    results = []
    for rank, g in enumerate(groups[:MAX_RESULTS], 1):
        top = max(n for _, n in g["members"])
        # label: the most specific phrase that still covers a good share of the story
        label = max((t for t, n in g["members"] if n >= 0.35 * top), key=lambda t: (len(t.split()), len(t)))
        related = [t for t, _ in g["members"] if t != label]
        hits = list(g["items"].values())
        sources = {i.source for i in hits}
        by_source: dict[str, list[SourceItem]] = defaultdict(list)
        for item in sorted(hits, key=lambda i: (-i.engagement, -i.published_at.timestamp())):
            by_source[item.source].append(item)
        picked = []
        while len(picked) < 6 and any(by_source.values()):
            for queue in by_source.values():
                if queue and len(picked) < 6:
                    picked.append(queue.pop(0))
        d = Discovery(term=display_form(label, hits), related=",".join(related[:6]), mentions=len(hits), previous_mentions=len(g["prev"]),
                      source_count=len(sources), sources=",".join(sorted(sources)),
                      item_ids=",".join(str(i.id) for i in picked), rank=rank)
        session.add(d)
        results.append(d)
    session.commit()
    return results
