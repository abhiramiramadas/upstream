"""Daily mention history per topic.

Counts are recomputed for every complete day that all sources cover (so a day
when one source's data hadn't reached back yet isn't recorded as quiet), and
kept after the items themselves age out of the archive, for up to KEEP_DAYS.
"""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
from sqlalchemy import func
from sqlmodel import Session, delete, select
from .models import SourceItem, TopicDay, Trend, TrendItemLink, utcnow

KEEP_DAYS = 400
SERIES_DAYS = 30


def covered_days(session: Session, now: datetime) -> tuple[date, date] | None:
    """First and last complete day for which every source has data.

    The end is the day before the *least* up-to-date source's newest item: arXiv, for
    example, dates papers by submission but announces them a day or two later, so its
    latest days always look quiet until they fill in.
    """
    spans = session.exec(
        select(SourceItem.source, func.min(SourceItem.published_at), func.max(SourceItem.published_at))
        .where(SourceItem.is_demo == False).group_by(SourceItem.source)  # noqa: E712
    ).all()
    if not spans:
        return None
    first = max(lo for _, lo, _ in spans).date() + timedelta(days=1)          # that day itself may be partial
    last = min(min(hi for _, _, hi in spans).date() - timedelta(days=1),      # slowest source's last full day
               now.date() - timedelta(days=1))
    return (first, last) if first <= last else None


def update_history(session: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    span = covered_days(session, now)
    if span:
        first, last = span
        start = datetime.combine(first, datetime.min.time())
        end = datetime.combine(last + timedelta(days=1), datetime.min.time())
        rows = session.exec(
            select(Trend.slug, func.date(SourceItem.published_at), func.count())
            .join(TrendItemLink, TrendItemLink.trend_id == Trend.id)
            .join(SourceItem, SourceItem.id == TrendItemLink.item_id)
            .where(SourceItem.published_at >= start, SourceItem.published_at < end, SourceItem.is_demo == False)  # noqa: E712
            .group_by(Trend.slug, func.date(SourceItem.published_at))
        ).all()
        counts = {(slug, str(day)): n for slug, day, n in rows}
        slugs = session.exec(select(Trend.slug)).all()
        session.exec(delete(TopicDay).where(TopicDay.day >= first.isoformat(), TopicDay.day <= last.isoformat()))
        day = first
        while day <= last:
            for slug in slugs:
                session.add(TopicDay(slug=slug, day=day.isoformat(), mentions=counts.get((slug, day.isoformat()), 0)))
            day += timedelta(days=1)
    cutoff = (now.date() - timedelta(days=KEEP_DAYS)).isoformat()
    session.exec(delete(TopicDay).where(TopicDay.day < cutoff))
    session.commit()
    return session.exec(select(func.count()).select_from(TopicDay)).one()


def series(session: Session, slugs: list[str], days: int = SERIES_DAYS, now: datetime | None = None) -> dict:
    """{"days": [...ISO dates...], "series": {slug: [count or None per day]}} ending on the last day
    every source has fully reported. None means no data for that day, not zero."""
    now = now or utcnow()
    newest = session.exec(select(func.max(TopicDay.day))).one()
    last = date.fromisoformat(newest) if newest else now.date() - timedelta(days=1)
    dates = [(last - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    rows = session.exec(select(TopicDay).where(TopicDay.day >= dates[0], TopicDay.slug.in_(slugs))).all()
    known = {(r.slug, r.day): r.mentions for r in rows}
    return {"days": dates, "series": {s: [known.get((s, d)) for d in dates] for s in slugs}}


def export_history(session: Session, path: Path) -> int:
    data: dict[str, dict[str, int]] = {}
    for row in session.exec(select(TopicDay)).all():
        data.setdefault(row.slug, {})[row.day] = row.mentions
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "topics": data}, separators=(",", ":")))
    return sum(len(v) for v in data.values())


def import_history(session: Session, path: Path) -> int:
    """Merge stored history; days already present locally win (they come from fuller data)."""
    if not path.exists():
        return 0
    existing = {(r.slug, r.day) for r in session.exec(select(TopicDay)).all()}
    added = 0
    for slug, days in json.loads(path.read_text()).get("topics", {}).items():
        for day, n in days.items():
            if (slug, day) not in existing:
                session.add(TopicDay(slug=slug, day=day, mentions=int(n)))
                added += 1
    session.commit()
    return added
