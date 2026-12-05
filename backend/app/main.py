import os
from contextlib import asynccontextmanager
from typing import List
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select
from .database import create_db_and_tables, engine, get_session
from .models import Trend, SourceItem
from .schemas import TrendRead, SourceItemRead
from .seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    with Session(engine) as session:
        seed_if_empty(session)
    yield


CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]

app = FastAPI(
    title="UPSTREAM API",
    description="Technology trend intelligence API",
    version="0.1.0",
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


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "upstream-api", "version": "0.1.0"}


@app.get("/api/trends", response_model=List[TrendRead])
def list_trends(
    category: str | None = Query(default=None),
    session: Session = Depends(get_session),
):
    statement = select(Trend).order_by(Trend.momentum.desc())
    if category and category.lower() != "all":
        statement = statement.where(Trend.category == category)
    return session.exec(statement).all()


@app.get("/api/trends/{trend_id}", response_model=TrendRead)
def get_trend(trend_id: int, session: Session = Depends(get_session)):
    trend = session.get(Trend, trend_id)
    if not trend:
        raise HTTPException(status_code=404, detail="Trend not found")
    return trend


@app.get("/api/sources", response_model=List[SourceItemRead])
def list_sources(
    topic: str | None = Query(default=None),
    session: Session = Depends(get_session),
):
    statement = select(SourceItem).order_by(SourceItem.published_at.desc())
    if topic:
        statement = statement.where(SourceItem.topic == topic)
    return session.exec(statement).all()
