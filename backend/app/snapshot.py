"""Static snapshots, so a backend-less site (GitHub Pages) can show live data.

    python -m app.snapshot import items.json history.json             # restore archive + history
    python -m app.snapshot export ../docs/data items.json history.json

`export` writes snapshot.json: exactly what the API's endpoints would return, so
the dashboard reads it with the same code. It also writes the item archive (the
last ARCHIVE_DAYS of items with their topic links), which the next scheduled run
imports first, so week-over-week growth survives between runs.
"""
from datetime import datetime, timedelta, timezone
import json
import os
import sys
from pathlib import Path
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from .database import create_db_and_tables, engine, get_session
from .models import SourceItem, Trend, TrendItemLink, utcnow
from .pipeline import ensure_topics

ARCHIVE_DAYS = 21
ARCHIVE_SUMMARY_CHARS = 1000  # same as stored, so re-matching after a restore gives the same topics
ITEM_FIELDS = ("external_id", "canonical_url", "title", "source", "url", "summary", "author", "engagement", "topic")
OPTIONAL_FIELDS = ("tags",)   # absent from archives written before they existed


def _api(session: Session) -> TestClient:
    from .main import app

    def override():
        yield session
    app.dependency_overrides[get_session] = override
    return TestClient(app)  # no `with`: lifespan (seeding, scheduler) does not run


def export_snapshot(session: Session, out_dir: Path) -> Path:
    api = _api(session)
    try:
        get = lambda path: api.get(path).raise_for_status().json()  # noqa: E731
        trends = get("/api/trends")
        snapshot = {
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "stats": get("/api/stats"),
            "trends": trends,
            "sources": get("/api/sources?limit=12"),
            "activity": get("/api/activity?days=7"),
            "runs": get("/api/runs?limit=8"),
            "details": {str(t["id"]): get(f"/api/trends/{t['id']}") for t in trends},
            "discoveries": get("/api/discoveries"),
            "history": get("/api/history?days=90"),
        }
    finally:
        from .main import app
        app.dependency_overrides.clear()
    out_dir.mkdir(parents=True, exist_ok=True)
    from .models import Report
    from .report import week_id, write_report_files
    current = session.get(Report, week_id(utcnow().date()))
    if current:
        write_report_files(json.loads(current.body), out_dir / "reports")
    from .alerts import update_feed
    from .opendata import export_csv
    update_feed(session, out_dir, utcnow())
    items_csv = os.getenv("ITEMS_CSV")   # the workflow publishes the big item list on the data branch
    export_csv(session, out_dir, Path(items_csv) if items_csv else None)
    path = out_dir / "snapshot.json"
    path.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))
    return path


def export_archive(session: Session, path: Path) -> int:
    cutoff = utcnow() - timedelta(days=ARCHIVE_DAYS)
    items = session.exec(select(SourceItem).where(SourceItem.published_at >= cutoff, SourceItem.is_demo == False)  # noqa: E712
                         .order_by(SourceItem.published_at.desc())).all()
    slug_by_id = {t.id: t.slug for t in session.exec(select(Trend)).all()}
    links: dict[int, list[str]] = {}
    for trend_id, item_id in session.exec(select(TrendItemLink.trend_id, TrendItemLink.item_id)).all():
        links.setdefault(item_id, []).append(slug_by_id[trend_id])
    rows = [{**{f: getattr(i, f) for f in ITEM_FIELDS + OPTIONAL_FIELDS}, "summary": i.summary[:ARCHIVE_SUMMARY_CHARS],
             "published_at": i.published_at.isoformat(), "collected_at": i.collected_at.isoformat(),
             "topics": sorted(links.get(i.id, []))} for i in items]
    ext_by_id = {i.id: i.external_id for i in items}
    explanations = {}
    for t in session.exec(select(Trend).where(Trend.explanation != "")).all():
        cited = [int(x) for x in t.explanation_item_ids.split(",") if x]
        if all(c in ext_by_id for c in cited):
            explanations[t.slug] = {"text": t.explanation, "model": t.explanation_model, "key": t.explanation_key,
                                    "cites": [ext_by_id[c] for c in cited]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "items": rows, "explanations": explanations},
                               ensure_ascii=False, separators=(",", ":")))
    return len(rows)


def import_archive(session: Session, path: Path) -> int:
    if not path.exists():
        return 0
    trends = ensure_topics(session)
    known = set(session.exec(select(SourceItem.external_id)).all())
    data = json.loads(path.read_text())
    added = 0
    for row in data["items"]:
        if row["external_id"] in known:
            continue
        item = SourceItem(**{f: row[f] for f in ITEM_FIELDS}, **{f: row[f] for f in OPTIONAL_FIELDS if f in row},
                          published_at=datetime.fromisoformat(row["published_at"]),
                          collected_at=datetime.fromisoformat(row["collected_at"]))
        session.add(item)
        added += 1
    session.commit()
    if added:
        from .pipeline import rematch_all
        rematch_all(session)   # links come from the current topic rules, not the archive's
    id_by_ext = dict(session.exec(select(SourceItem.external_id, SourceItem.id)).all())
    for slug, e in data.get("explanations", {}).items():
        trend = trends.get(slug)
        if trend and not trend.explanation and all(x in id_by_ext for x in e["cites"]):
            trend.explanation, trend.explanation_model, trend.explanation_key = e["text"], e["model"], e["key"]
            trend.explanation_item_ids = ",".join(str(id_by_ext[x]) for x in e["cites"])
    session.commit()
    return added


def main(argv: list[str]) -> int:
    """import ITEMS [HISTORY]    |    export OUT_DIR ITEMS [HISTORY]"""
    if not argv or argv[0] not in ("import", "export"):
        print(__doc__)
        return 2
    from .history import export_history, import_history
    from .report import import_report_files
    create_db_and_tables()
    with Session(engine) as session:
        if argv[0] == "import":
            print(f"imported {import_archive(session, Path(argv[1]))} items")
            if len(argv) > 2:
                print(f"imported {import_history(session, Path(argv[2]))} history rows")
        else:
            out = Path(argv[1])
            print(f"loaded {import_report_files(session, out / 'reports')} past reports")
            print(f"wrote {export_snapshot(session, out)}")
            if len(argv) > 2:
                print(f"archived {export_archive(session, Path(argv[2]))} items")
            if len(argv) > 3:
                print(f"saved {export_history(session, Path(argv[3]))} history rows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
