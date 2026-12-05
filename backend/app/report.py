"""Weekly reports, one per ISO week (Monday to Sunday, UTC).

Each collection rewrites the current week's report, so it fills in as the week
goes and stops changing once the week is over. Reports are kept for good, as
JSON files next to the snapshot, and listed in reports/index.json.
"""
from datetime import date, datetime, timedelta
import hashlib
import json
import logging
from pathlib import Path
import httpx
from sqlalchemy import func
from sqlmodel import Session, select
from . import explain
from .history import series
from .models import Discovery, Report, SourceItem, Trend, utcnow

log = logging.getLogger("upstream.report")
MOVER_MIN_MENTIONS = 10

SUMMARY_PROMPT = """You are writing the opening paragraph of UPSTREAM's weekly technology trend report.
Use ONLY the facts below. Write 3 plain sentences: what led the week, what moved most, and what is new.
Do not invent names, numbers or causes. Do not use hype words (surging, exploding, booming).

{facts}"""


def week_id(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def week_bounds(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def _trend_row(t: Trend) -> dict:
    return {"name": t.name, "slug": t.slug, "category": t.category, "momentum": t.momentum,
            "mentions": t.mentions, "change_percent": t.change_percent, "is_emerging": t.is_emerging,
            "signal_reason": t.signal_reason}


def _item_row(i: SourceItem) -> dict:
    return {"title": i.title, "url": i.url, "source": i.source, "topic": i.topic, "engagement": i.engagement,
            "published_at": i.published_at.isoformat() + "Z"}


def build_report(session: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    start, end = week_bounds(now.date())
    trends = session.exec(select(Trend).where(Trend.mentions > 0, Trend.is_demo == False)  # noqa: E712
                          .order_by(Trend.momentum.desc())).all()
    comparable = [t for t in trends if t.compared_mentions + t.previous_mentions >= MOVER_MIN_MENTIONS
                  and (t.compared_mentions or t.previous_mentions)]
    risers = sorted((t for t in comparable if t.change_percent > 0), key=lambda t: -t.change_percent)[:3]
    fallers = sorted((t for t in comparable if t.change_percent < 0), key=lambda t: t.change_percent)[:3]

    week_start = datetime.combine(start, datetime.min.time())
    counts = dict(session.exec(
        select(SourceItem.source, func.count()).where(SourceItem.published_at >= week_start,
                                                      SourceItem.published_at <= now,
                                                      SourceItem.is_demo == False)  # noqa: E712
        .group_by(SourceItem.source)).all())
    highlights = []
    for src in sorted(counts):
        top = session.exec(select(SourceItem).where(SourceItem.source == src, SourceItem.published_at >= week_start,
                                                    SourceItem.topic != "", SourceItem.is_demo == False)  # noqa: E712
                           .order_by(SourceItem.engagement.desc(), SourceItem.published_at.desc()).limit(2)).all()
        highlights += [_item_row(i) for i in top]

    discoveries = []
    for d in session.exec(select(Discovery).order_by(Discovery.rank).limit(5)).all():
        first = session.get(SourceItem, int(d.item_ids.split(",")[0])) if d.item_ids else None
        discoveries.append({"term": d.term, "related": [r for r in d.related.split(",") if r], "mentions": d.mentions,
                            "previous_mentions": d.previous_mentions, "sources": d.sources.split(","),
                            "example": _item_row(first) if first else None})

    top = trends[:5]
    spark = series(session, [t.slug for t in top], days=7, now=now)
    report = {
        "week": week_id(start), "period_start": start.isoformat(), "period_end": end.isoformat(),
        "generated_at": now.isoformat() + "Z",
        "items_by_source": counts, "items_total": sum(counts.values()),
        "top_trends": [{**_trend_row(t), "last_7_days": spark["series"].get(t.slug)} for t in top],
        "risers": [_trend_row(t) for t in risers], "fallers": [_trend_row(t) for t in fallers],
        "emerging": [_trend_row(t) for t in trends if t.is_emerging],
        "discoveries": discoveries, "highlights": highlights,
    }
    report["summary"], report["summary_model"] = _summary(report)
    return report


def _facts(r: dict) -> str:
    lines = [f"Week {r['week']} ({r['period_start']} to {r['period_end']}), {r['items_total']} items collected."]
    lines.append("Top by momentum: " + "; ".join(f"{t['name']} ({t['momentum']}/100, {t['change_percent']:+}%)" for t in r["top_trends"]))
    if r["risers"]:
        lines.append("Biggest risers: " + "; ".join(f"{t['name']} {t['change_percent']:+}%" for t in r["risers"]))
    if r["fallers"]:
        lines.append("Biggest fallers: " + "; ".join(f"{t['name']} {t['change_percent']:+}%" for t in r["fallers"]))
    if r["emerging"]:
        lines.append("Emerging signals: " + "; ".join(t["name"] for t in r["emerging"]))
    if r["discoveries"]:
        lines.append("New phrases not yet tracked: " + "; ".join(
            f"'{d['term']}' (e.g. “{d['example']['title']}”)" if d["example"] else f"'{d['term']}'" for d in r["discoveries"]))
    return "\n".join(lines)


def _template_summary(r: dict) -> str:
    parts = []
    if r["top_trends"]:
        names = [t["name"] for t in r["top_trends"][:3]]
        parts.append(f"{names[0]} led the week" + (f", followed by {' and '.join(names[1:])}." if len(names) > 1 else "."))
    if r["risers"]:
        t = r["risers"][0]
        parts.append(f"The biggest riser was {t['name']} ({t['change_percent']:+}% week over week).")
    if r["discoveries"]:
        parts.append("New this week, and not yet tracked as a topic: " + ", ".join(f"“{d['term']}”" for d in r["discoveries"][:3]) + ".")
    return " ".join(parts) or "Not enough data yet for this week."


_summary_cache: dict[str, tuple[str, str]] = {}


def _summary(report: dict) -> tuple[str, str]:
    facts = _facts(report)
    model = explain.current_model()
    if model == explain.SUMMARY_MODEL:
        return _template_summary(report), explain.SUMMARY_MODEL
    key = hashlib.sha1((model + facts).encode()).hexdigest()
    if key in _summary_cache:
        return _summary_cache[key]
    try:
        with httpx.Client(timeout=httpx.Timeout(30.0)) as client:
            prompt = SUMMARY_PROMPT.format(facts=facts)
            text = (explain._ask_anthropic(client, prompt) if explain.config.anthropic_key()
                    else explain._ask_gemini(client, prompt)).strip()
        if text:
            _summary_cache[key] = (text, model)
            return text, model
    except (explain.QuotaExhausted, httpx.HTTPError) as exc:
        log.warning("report summary fell back to template: %s", exc)
    return _template_summary(report), explain.SUMMARY_MODEL


def save_report(session: Session, report: dict) -> None:
    existing = session.get(Report, report["week"])
    body = json.dumps(report, ensure_ascii=False)
    if existing:
        existing.body, existing.generated_at = body, utcnow()
    else:
        session.add(Report(week=report["week"], body=body))
    session.commit()


def write_report_files(report: dict, out_dir: Path) -> Path:
    """Write this week's report and rebuild index.json from every report file present."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{report['week']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    index = []
    for f in sorted(out_dir.glob("*-W*.json"), reverse=True):
        r = json.loads(f.read_text())
        lead = r["top_trends"][0]["name"] if r.get("top_trends") else None
        index.append({"week": r["week"], "period_start": r["period_start"], "period_end": r["period_end"],
                      "generated_at": r["generated_at"], "items_total": r["items_total"], "lead": lead,
                      "emerging": len(r.get("emerging", [])), "discoveries": len(r.get("discoveries", []))})
    (out_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    return path


def import_report_files(session: Session, out_dir: Path) -> int:
    """Load published reports (so the local API can serve past weeks too)."""
    added = 0
    for f in out_dir.glob("*-W*.json"):
        r = json.loads(f.read_text())
        if not session.get(Report, r["week"]):
            session.add(Report(week=r["week"], body=f.read_text()))
            added += 1
    session.commit()
    return added
