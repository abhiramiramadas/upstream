"""Recent arXiv papers via the public export API (Atom feed)."""
from datetime import datetime
import re
import time
import feedparser
import httpx
from .base import RawItem, from_struct_time
from .. import config

API = "https://export.arxiv.org/api/query"
PAGE_SIZE = 1000
MAX_PAGES = 12          # ~600 papers a day across the default categories
PAUSE_SECONDS = 3       # arXiv asks API clients to wait 3 seconds between calls


def collect(client: httpx.Client, since: datetime, pause: float = PAUSE_SECONDS) -> list[RawItem]:
    query = " OR ".join(f"cat:{c}" for c in config.arxiv_categories())
    items: list[RawItem] = []
    for page in range(MAX_PAGES):
        if page:
            time.sleep(pause)
        response = client.get(API, params={
            "search_query": query, "sortBy": "submittedDate", "sortOrder": "descending",
            "start": page * PAGE_SIZE, "max_results": PAGE_SIZE,
        })
        response.raise_for_status()
        batch = parse_feed(response.content)
        items.extend(i for i in batch if i.published_at >= since)
        if len(batch) < PAGE_SIZE or (batch and min(i.published_at for i in batch) < since):
            break
    return items


def parse_feed(content: bytes) -> list[RawItem]:
    out: list[RawItem] = []
    for entry in feedparser.parse(content).entries:
        arxiv_id = (entry.get("id") or "").rsplit("/abs/", 1)[-1]
        published = from_struct_time(entry.get("published_parsed"))
        if not arxiv_id or not entry.get("title") or not published:
            continue
        base_id = re.sub(r"v\d+$", "", arxiv_id)
        authors = ", ".join(a.get("name", "") for a in entry.get("authors", [])[:3])
        out.append(RawItem(
            external_id=f"arxiv:{base_id}",
            title=entry.title,
            url=f"https://arxiv.org/abs/{base_id}",
            source="arXiv",
            published_at=published,
            summary=entry.get("summary", ""),
            author=authors,
        ))
    return out
