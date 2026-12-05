"""Any RSS or Atom feed. Feeds are configured with RSS_FEEDS in backend/.env."""
from datetime import datetime
import hashlib
import feedparser
import httpx
from .base import RawItem, from_struct_time
from .. import config


def collect(client: httpx.Client, since: datetime, feeds: list[str] | None = None) -> list[RawItem]:
    items: list[RawItem] = []
    errors: list[str] = []
    for feed_url in feeds or config.rss_feeds():
        try:
            response = client.get(feed_url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            errors.append(f"{feed_url}: {exc.__class__.__name__}")
            continue
        items.extend(i for i in parse_feed(response.content, feed_url) if i.published_at >= since)
    if errors and not items:
        raise RuntimeError("; ".join(errors))
    return items


def parse_feed(content: bytes, feed_url: str) -> list[RawItem]:
    parsed = feedparser.parse(content)
    feed_title = parsed.feed.get("title") or feed_url
    out: list[RawItem] = []
    for entry in parsed.entries:
        link = entry.get("link")
        title = entry.get("title")
        published = from_struct_time(entry.get("published_parsed") or entry.get("updated_parsed"))
        if not link or not title or not published:
            continue
        uid = entry.get("id") or link
        tags = " ".join(t.get("term", "") for t in entry.get("tags", []) if isinstance(t, dict))
        out.append(RawItem(
            external_id="rss:" + hashlib.sha1(uid.encode()).hexdigest()[:20],
            title=title,
            url=link,
            source="RSS",
            published_at=published,
            summary=entry.get("summary", ""),
            author=entry.get("author") or feed_title,
            extra_text=tags,
        ))
    return out
