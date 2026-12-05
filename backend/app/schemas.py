from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, field_serializer


class _UTC(BaseModel):
    """Timestamps are stored as naive UTC; send them with an explicit offset."""

    @field_serializer("*", when_used="json", check_fields=False)
    def _utc(self, value):
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        return value


class TrendRead(_UTC):
    id: int
    slug: str
    name: str
    category: str
    summary: str
    momentum: int
    mentions: int
    previous_mentions: int
    compared_mentions: int = 0
    change_percent: float
    source_count: int
    is_emerging: bool
    signal_reason: str
    is_demo: bool
    explanation: str = ""
    explanation_model: str = ""
    series: list[Optional[int]] = []   # mentions per day, last 30 complete days (None = no data yet)
    updated_at: datetime


class SourceItemRead(_UTC):
    id: int
    via: str = "keyword"   # how the item was filed under the trend being viewed
    title: str
    source: str
    url: str
    topic: str
    author: str
    engagement: int
    is_demo: bool
    published_at: datetime


class TrendDetail(TrendRead):
    evidence: list[SourceItemRead]
    citations: list[SourceItemRead] = []   # citations[n-1] is what "[n]" in the explanation points to


class ActivityPoint(BaseModel):
    date: str
    day: str
    signals: int


class CollectionRunRead(_UTC):
    id: int
    source: str
    started_at: datetime
    finished_at: Optional[datetime]
    fetched: int
    new_items: int
    error: str


class Stats(_UTC):
    data_mode: str            # "live" or "demo"
    tracked_trends: int
    signals_collected: int
    emerging_signals: int
    data_sources: int
    source_names: list[str] = []
    last_collected_at: Optional[datetime]


class DiscoveryRead(BaseModel):
    term: str
    kind: str = "phrase"
    related: list[str]
    mentions: int
    previous_mentions: int
    sources: list[str]
    rank: int
    items: list[SourceItemRead]


class HistoryRead(BaseModel):
    days: list[str]
    series: dict[str, list[Optional[int]]]
