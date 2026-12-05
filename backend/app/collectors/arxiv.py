"""Recent arXiv papers via the public export API (Atom feed)."""
from datetime import datetime
import re
import feedparser
import httpx
from .base import RawItem, from_struct_time
from .. import config

API = "https://export.arxiv.org/api/query"
MAX_RESULTS = 300


def collect(client: httpx.Client, since: datetime) -> list[RawItem]:
    query = " OR ".join(f"cat:{c}" for c in config.arxiv_categories())
    response = client.get(API, params={
        "search_query": query,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
        "max_results": MAX_RESULTS,
    })
    response.raise_for_status()
    return [i for i in parse_feed(response.content) if i.published_at >= since]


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
