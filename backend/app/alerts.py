"""Alerts feed: an RSS file anyone can subscribe to, no account needed.

Each run turns the current state into events with stable ids (a trend newly
emerging this week, a story new on the radar this week, a finished weekly
report). Events not seen before are added to docs/data/alerts.json with the
time they were first seen, and alerts.xml is rebuilt from the newest ones.
Readers deduplicate by id, so an event is announced once.
"""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import json
from pathlib import Path
from xml.sax.saxutils import escape
from sqlmodel import Session, select
from . import config
from .models import Discovery, Report, SourceItem, Trend, utcnow
from .report import week_id

KEEP = 100
FEED_SIZE = 40


def current_events(session: Session, now: datetime) -> list[dict]:
    week = week_id(now.date())
    site = config.site_url()
    events = []
    for t in session.exec(select(Trend).where(Trend.is_emerging == True, Trend.is_demo == False)).all():  # noqa: E712
        events.append({"id": f"emerging:{t.slug}:{week}", "kind": "emerging", "title": f"Emerging: {t.name}",
                       "text": f"{t.signal_reason}." if t.signal_reason else f"{t.name} is accelerating.",
                       "link": f"{site}#signals"})
    for d in session.exec(select(Discovery).order_by(Discovery.rank)).all():
        first = session.get(SourceItem, int(d.item_ids.split(",")[0])) if d.item_ids else None
        was = f"{d.previous_mentions} the week before" if d.previous_mentions else "none the week before"
        text = f"{d.mentions} mentions this week, {was}, across {d.sources.replace(',', ', ')}."
        if first:
            text += f" For example: “{first.title}”."
        events.append({"id": f"radar:{d.term.lower()}:{week}", "kind": "radar", "title": f"New on the radar: {d.term}",
                       "text": text, "link": first.url if first else f"{site}#radar"})
    last_week = week_id((now - timedelta(days=7)).date())
    report = session.get(Report, last_week)
    if report:
        body = json.loads(report.body)
        events.append({"id": f"report:{last_week}", "kind": "report",
                       "title": f"Weekly report: {body['period_start']} to {body['period_end']}",
                       "text": body.get("summary", ""), "link": f"{site}#reports"})
    return events


def update_feed(session: Session, out_dir: Path, now: datetime | None = None) -> int:
    """Merge new events into alerts.json and rebuild alerts.xml. Returns how many were new."""
    now = now or utcnow()
    out_dir.mkdir(parents=True, exist_ok=True)
    store = out_dir / "alerts.json"
    try:
        known = json.loads(store.read_text()) if store.exists() else []
    except ValueError:
        known = []
    seen = {e["id"] for e in known}
    stamp = now.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    new = [{**e, "published": stamp} for e in current_events(session, now) if e["id"] not in seen]
    events = sorted(known + new, key=lambda e: e["published"], reverse=True)[:KEEP]
    store.write_text(json.dumps(events, ensure_ascii=False, separators=(",", ":")))
    (out_dir / "alerts.xml").write_text(render_rss(events[:FEED_SIZE], now))
    return len(new)


def render_rss(events: list[dict], now: datetime) -> str:
    site = config.site_url()
    def date(iso):
        return format_datetime(datetime.fromisoformat(iso.replace("Z", "+00:00")))
    items = "".join(
        f"<item><title>{escape(e['title'])}</title><link>{escape(e['link'])}</link>"
        f"<guid isPermaLink=\"false\">{escape(e['id'])}</guid><pubDate>{date(e['published'])}</pubDate>"
        f"<category>{escape(e['kind'])}</category><description>{escape(e['text'])}</description></item>"
        for e in events)
    built = format_datetime(now.replace(tzinfo=timezone.utc))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f"<title>UPSTREAM alerts</title><link>{escape(site)}</link>"
            "<description>New emerging signals, stories new on the radar, and weekly reports from UPSTREAM.</description>"
            f"<lastBuildDate>{built}</lastBuildDate><ttl>360</ttl>{items}</channel></rss>\n")
