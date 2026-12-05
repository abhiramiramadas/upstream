from datetime import datetime, timezone
from typing import Optional
from sqlmodel import SQLModel, Field


class Trend(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    category: str
    summary: str
    momentum: int
    mentions: int
    change_percent: float
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SourceItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    source: str
    url: str
    topic: str
    published_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
