from datetime import datetime, timezone
from typing import Optional
from sqlmodel import SQLModel, Field


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite stores no timezone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Trend(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(index=True, unique=True)
    name: str = Field(index=True)
    category: str
    summary: str
    momentum: int = 0
    mentions: int = 0            # mentions in the current window
    previous_mentions: int = 0   # mentions in the window before it (comparable sources, coverage-scaled)
    compared_mentions: int = 0   # current mentions from sources that also cover the previous window
    change_percent: float = 0.0
    source_count: int = 0
    is_emerging: bool = False
    signal_reason: str = ""
    is_demo: bool = False
    explanation: str = ""          # 2-3 sentences with [n] citations into explanation_item_ids
    explanation_item_ids: str = "" # comma-separated SourceItem ids, in citation order
    explanation_model: str = ""    # which model wrote it, or "evidence-summary" when no AI key is set
    explanation_key: str = ""      # hash of the evidence used, so unchanged trends aren't re-explained
    updated_at: datetime = Field(default_factory=utcnow)


class SourceItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    external_id: str = Field(index=True, unique=True)
    canonical_url: str = Field(index=True, unique=True)
    title: str
    source: str = Field(index=True)
    url: str
    summary: str = ""
    author: str = ""
    engagement: int = 0          # points, stars, comments: whatever the source offers
    topic: str = ""              # name of the strongest matching trend, for display
    tags: str = ""               # source tags / repo topics, used for matching only
    is_demo: bool = False
    published_at: datetime = Field(default_factory=utcnow, index=True)
    collected_at: datetime = Field(default_factory=utcnow)


class TrendItemLink(SQLModel, table=True):
    trend_id: int = Field(foreign_key="trend.id", primary_key=True)
    item_id: int = Field(foreign_key="sourceitem.id", primary_key=True)
    via: str = "keyword"         # "keyword" (topic phrases) or "meaning" (nearest keyword-matched neighbours)


class CollectionRun(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    source: str
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None
    fetched: int = 0
    new_items: int = 0
    error: str = ""


class TopicDay(SQLModel, table=True):
    """Mentions of one topic on one (UTC) day. Kept for a year; recomputed while items exist."""
    slug: str = Field(primary_key=True)
    day: str = Field(primary_key=True)      # ISO date
    mentions: int = 0


class Discovery(SQLModel, table=True):
    """A phrase rising fast across sources that no topic covers yet. Rebuilt every run."""
    id: Optional[int] = Field(default=None, primary_key=True)
    term: str = Field(index=True)
    kind: str = "phrase"         # "phrase" (rising name or phrase) or "meaning" (cluster found by embeddings)
    related: str = ""            # other phrases grouped in, comma-separated
    mentions: int = 0
    previous_mentions: int = 0
    source_count: int = 0
    sources: str = ""            # comma-separated
    item_ids: str = ""           # comma-separated SourceItem ids, best first
    rank: int = 0


class Report(SQLModel, table=True):
    """Weekly report, one per ISO week (e.g. 2026-W49), as JSON."""
    week: str = Field(primary_key=True)
    generated_at: datetime = Field(default_factory=utcnow)
    body: str = "{}"
