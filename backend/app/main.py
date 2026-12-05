import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import List
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlmodel import Session, select
from . import config
from .collectors import COLLECTORS
from .database import create_db_and_tables, engine, get_session
from .history import series as history_series
from .models import CollectionRun, Discovery, Report, SourceItem, Trend, TrendItemLink, utcnow
from .pipeline import CollectionBusy, has_live_data, run_collection
from .schemas import (ActivityPoint, CollectionRunRead, DiscoveryRead, HistoryRead, SourceItemRead, Stats,
                      TrendDetail, TrendRead)
from .seed import seed_if_empty

log = logging.getLogger("upstream")
DEMO_ACTIVITY = [28, 35, 31, 48, 43, 59, 68]


def _scheduler(stop: threading.Event, minutes: int):
    while not stop.wait(minutes * 60):
        try:
            with Session(engine) as session:
                run_collection(session)
        except CollectionBusy:
            pass
        except Exception:  # keep the loop alive
            log.exception("scheduled collection failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    with Session(engine) as session:
        seed_if_empty(session)
    stop = threading.Event()
    if (minutes := config.collect_interval_minutes()) > 0:
        threading.Thread(target=_scheduler, args=(stop, minutes), daemon=True).start()
    yield
    stop.set()


CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]

app = FastAPI(
    title="UPSTREAM API",
    description="Technology trend intelligence API",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _mode(session: Session) -> str:
    return "live" if has_live_data(session) else "demo"


@app.get("/api/health")
def health(session: Session = Depends(get_session)):
    return {"status": "ok", "service": "upstream-api", "version": app.version, "data_mode": _mode(session)}


@app.get("/api/trends", response_model=List[TrendRead])
def list_trends(
    category: str | None = Query(default=None),
    emerging: bool = Query(default=False, description="Only Emerging Signals"),
    session: Session = Depends(get_session),
):
    statement = select(Trend).where((Trend.mentions > 0) | (Trend.previous_mentions > 0))
    if category and category.lower() != "all":
        statement = statement.where(Trend.category == category)
    if emerging:
        statement = statement.where(Trend.is_emerging == True)  # noqa: E712
    trends = session.exec(statement.order_by(Trend.momentum.desc(), Trend.mentions.desc())).all()
    spark = history_series(session, [t.slug for t in trends])["series"] if trends else {}
    return [TrendRead(**t.model_dump(), series=spark.get(t.slug, [])) for t in trends]


@app.get("/api/signals", response_model=List[TrendRead])
def emerging_signals(session: Session = Depends(get_session)):
    return list_trends(category=None, emerging=True, session=session)


@app.get("/api/trends/{trend_id}", response_model=TrendDetail)
def get_trend(trend_id: int, limit: int = Query(default=12, le=50), session: Session = Depends(get_session)):
    trend = session.get(Trend, trend_id)
    if not trend:
        raise HTTPException(status_code=404, detail="Trend not found")
    evidence_rows = session.exec(
        select(SourceItem, TrendItemLink.via).join(TrendItemLink, TrendItemLink.item_id == SourceItem.id)
        .where(TrendItemLink.trend_id == trend_id)
        .order_by(SourceItem.published_at.desc()).limit(limit)
    ).all()
    cited_ids = [int(x) for x in trend.explanation_item_ids.split(",") if x]
    cited = {i.id: i for i in session.exec(select(SourceItem).where(SourceItem.id.in_(cited_ids))).all()} if cited_ids else {}
    spark = history_series(session, [trend.slug])["series"][trend.slug]
    return TrendDetail(**trend.model_dump(), series=spark, evidence=[SourceItemRead(**i.model_dump(), via=via) for i, via in evidence_rows],
                       citations=[SourceItemRead(**cited[i].model_dump()) for i in cited_ids if i in cited])


@app.get("/api/sources", response_model=List[SourceItemRead])
def list_sources(
    topic: str | None = Query(default=None),
    source: str | None = Query(default=None),
    limit: int = Query(default=20, le=200),
    session: Session = Depends(get_session),
):
    statement = select(SourceItem)
    if topic:
        statement = statement.where(SourceItem.topic == topic)
    if source:
        statement = statement.where(SourceItem.source == source)
    return session.exec(statement.order_by(SourceItem.published_at.desc()).limit(limit)).all()


@app.get("/api/activity", response_model=List[ActivityPoint])
def activity(days: int = Query(default=7, ge=1, le=60), session: Session = Depends(get_session)):
    today = utcnow().date()
    dates = [today - timedelta(days=i) for i in range(days - 1, -1, -1)]
    if not has_live_data(session):
        series = (DEMO_ACTIVITY * 10)[-days:]
        return [ActivityPoint(date=d.isoformat(), day=d.strftime("%a"), signals=n) for d, n in zip(dates, series)]
    rows = session.exec(
        select(func.date(SourceItem.published_at), func.count())
        .where(SourceItem.published_at >= dates[0], SourceItem.is_demo == False)  # noqa: E712
        .group_by(func.date(SourceItem.published_at))
    ).all()
    counts = {str(d): n for d, n in rows}
    return [ActivityPoint(date=d.isoformat(), day=d.strftime("%a"), signals=counts.get(d.isoformat(), 0)) for d in dates]


@app.get("/api/stats", response_model=Stats)
def stats(session: Session = Depends(get_session)):
    trends = list_trends(category=None, emerging=False, session=session)
    live = has_live_data(session)
    if live:
        signals = session.exec(select(func.count()).select_from(SourceItem)).one()
        names = sorted(session.exec(select(SourceItem.source).distinct()).all())
    else:
        signals, names = sum(t.mentions for t in trends), ["Hacker News", "arXiv", "GitHub"]
    last = session.exec(select(func.max(CollectionRun.finished_at)).where(CollectionRun.error == "")).one()
    return Stats(data_mode="live" if live else "demo", tracked_trends=len(trends), signals_collected=signals,
                 emerging_signals=sum(t.is_emerging for t in trends), data_sources=len(names), source_names=names, last_collected_at=last)


@app.post("/api/collect", response_model=List[CollectionRunRead])
def collect(
    sources: str | None = Query(default=None, description="Comma-separated: " + ", ".join(COLLECTORS)),
    session: Session = Depends(get_session),
):
    names = [s.strip() for s in sources.split(",")] if sources else None
    if names and (unknown := [n for n in names if n not in COLLECTORS]):
        raise HTTPException(status_code=400, detail=f"Unknown source(s): {', '.join(unknown)}")
    try:
        return run_collection(session, names)
    except CollectionBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/api/runs", response_model=List[CollectionRunRead])
def list_runs(limit: int = Query(default=20, le=100), session: Session = Depends(get_session)):
    return session.exec(select(CollectionRun).order_by(CollectionRun.id.desc()).limit(limit)).all()


@app.get("/api/history", response_model=HistoryRead)
def history(slugs: str | None = Query(default=None, description="Comma-separated trend slugs (default: all)"),
            days: int = Query(default=30, ge=7, le=365), session: Session = Depends(get_session)):
    wanted = [x for x in (slugs or "").split(",") if x] or list(session.exec(select(Trend.slug)).all())
    return history_series(session, wanted, days=days)


@app.get("/api/discoveries", response_model=List[DiscoveryRead])
def discoveries(session: Session = Depends(get_session)):
    out = []
    for d in session.exec(select(Discovery).order_by(Discovery.rank)).all():
        ids = [int(x) for x in d.item_ids.split(",") if x]
        found = {i.id: i for i in session.exec(select(SourceItem).where(SourceItem.id.in_(ids))).all()} if ids else {}
        out.append(DiscoveryRead(term=d.term, kind=d.kind, related=[r for r in d.related.split(",") if r], mentions=d.mentions,
                                 previous_mentions=d.previous_mentions, sources=[x for x in d.sources.split(",") if x],
                                 rank=d.rank, items=[SourceItemRead(**found[i].model_dump()) for i in ids if i in found]))
    return out


@app.get("/api/reports")
def list_reports(session: Session = Depends(get_session)):
    import json
    out = []
    for r in session.exec(select(Report).order_by(Report.week.desc())).all():
        body = json.loads(r.body)
        out.append({"week": body["week"], "period_start": body["period_start"], "period_end": body["period_end"],
                    "generated_at": body["generated_at"], "items_total": body["items_total"],
                    "lead": body["top_trends"][0]["name"] if body.get("top_trends") else None,
                    "emerging": len(body.get("emerging", [])), "discoveries": len(body.get("discoveries", []))})
    return out


@app.get("/api/reports/{week}")
def get_report(week: str, session: Session = Depends(get_session)):
    import json
    report = session.get(Report, week)
    if not report:
        raise HTTPException(status_code=404, detail="No report for that week")
    return json.loads(report.body)
