"""Open data: CSV exports next to the snapshot, refreshed with every collection.

    data/trends.csv       one row per trend: momentum, mentions, growth, emerging flag
    data/history.csv      mentions per trend per day (long format: day, trend, mentions)
    data/discoveries.csv  New on the radar: phrase or meaning-based finds, with an example link
    items.csv             every item collected in the last 7 days, with its topic and link.
                          ~700 KB and rewritten every run, so it is published on the upstream-data
                          branch (replaced each run, no history) rather than committed to main.

Item titles and links belong to their original sources; UPSTREAM publishes them as
pointers, the same way the dashboard does.
"""
import csv
from datetime import timedelta
from pathlib import Path
from sqlmodel import Session, select
from .history import series
from .models import Discovery, SourceItem, Trend, TrendItemLink, utcnow


def _write(path: Path, header: list[str], rows) -> int:
    n = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for row in rows:
            w.writerow(row)
            n += 1
    return n


def export_csv(session: Session, out_dir: Path, items_path: Path | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    items_path = items_path or out_dir / "items.csv"
    now = utcnow()
    trends = session.exec(select(Trend).where((Trend.mentions > 0) | (Trend.previous_mentions > 0))
                          .order_by(Trend.momentum.desc())).all()
    counts = {}
    counts["trends.csv"] = _write(out_dir / "trends.csv",
        ["slug", "name", "category", "momentum", "mentions_this_week", "compared_mentions", "previous_week",
         "change_percent", "source_types", "emerging", "signal_reason"],
        ([t.slug, t.name, t.category, t.momentum, t.mentions, t.compared_mentions, t.previous_mentions,
          t.change_percent, t.source_count, int(t.is_emerging), t.signal_reason] for t in trends))
    h = series(session, [t.slug for t in session.exec(select(Trend)).all()], days=90, now=now)
    counts["history.csv"] = _write(out_dir / "history.csv", ["day", "trend", "mentions"],
        ((day, slug, v) for slug, values in h["series"].items() for day, v in zip(h["days"], values) if v is not None))
    discoveries = session.exec(select(Discovery).order_by(Discovery.rank)).all()
    def example(d):
        first = session.get(SourceItem, int(d.item_ids.split(",")[0])) if d.item_ids else None
        return (first.title, first.url) if first else ("", "")
    counts["discoveries.csv"] = _write(out_dir / "discoveries.csv",
        ["rank", "term", "found_by", "mentions_this_week", "previous_week", "sources", "related", "example_title", "example_url"],
        ([d.rank, d.term, d.kind, d.mentions, d.previous_mentions, d.sources.replace(",", "; "),
          d.related.replace(",", "; "), *example(d)] for d in discoveries))
    via = dict(session.exec(select(TrendItemLink.item_id, TrendItemLink.via)).all())
    items = session.exec(select(SourceItem).where(SourceItem.published_at > now - timedelta(days=7),
                                                  SourceItem.is_demo == False)  # noqa: E712
                         .order_by(SourceItem.published_at.desc())).all()
    counts["items.csv"] = _write(items_path,
        ["published_utc", "source", "title", "url", "topic", "matched_by", "engagement"],
        ([i.published_at.strftime("%Y-%m-%dT%H:%M:%SZ"), i.source, i.title, i.url, i.topic,
          via.get(i.id, "") if i.topic else "", i.engagement] for i in items))
    return counts
