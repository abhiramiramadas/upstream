from datetime import datetime
from pydantic import BaseModel


class TrendRead(BaseModel):
    id: int
    name: str
    category: str
    summary: str
    momentum: int
    mentions: int
    change_percent: float
    updated_at: datetime


class SourceItemRead(BaseModel):
    id: int
    title: str
    source: str
    url: str
    topic: str
    published_at: datetime
