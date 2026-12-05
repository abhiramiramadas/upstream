"""Hacker News stories via the public Algolia search API (no key needed)."""
from datetime import datetime, timezone
import httpx
from .base import RawItem, parse_iso

API = "https://hn.algolia.com/api/v1/search_by_date"
MIN_POINTS = 5     # skip stories nobody voted on
MAX_PAGES = 10     # 100 stories per page


def collect(client: httpx.Client, since: datetime) -> list[RawItem]:
    since_ts = int(since.replace(tzinfo=timezone.utc).timestamp())
    items: list[RawItem] = []
    for page in range(MAX_PAGES):
        response = client.get(API, params={
            "tags": "story",
            "numericFilters": f"created_at_i>{since_ts},points>={MIN_POINTS}",
            "hitsPerPage": 100,
            "page": page,
        })
        response.raise_for_status()
        data = response.json()
        for hit in data.get("hits", []):
            item = parse_hit(hit)
            if item:
                items.append(item)
        if page + 1 >= data.get("nbPages", 0):
            break
    return items


def parse_hit(hit: dict) -> RawItem | None:
    story_id = hit.get("objectID")
    title = hit.get("title") or hit.get("story_title")
    published = parse_iso(hit.get("created_at"))
    if not story_id or not title or not published:
        return None
    discussion = f"https://news.ycombinator.com/item?id={story_id}"
    return RawItem(
        external_id=f"hn:{story_id}",
        title=title,
        url=hit.get("url") or discussion,
        source="Hacker News",
        published_at=published,
        summary=hit.get("story_text") or "",
        author=hit.get("author") or "",
        engagement=int(hit.get("points") or 0) + int(hit.get("num_comments") or 0),
    )
