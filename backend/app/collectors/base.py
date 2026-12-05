"""Shared pieces for source collectors.

A collector is a function `collect(client, since) -> list[RawItem]`. It must not
touch the database; the pipeline handles storage, deduplication and errors.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import calendar
import re
import httpx

USER_AGENT = "UPSTREAM/0.2 (+https://github.com/abhiramiramadas/upstream-starter)"
TIMEOUT = httpx.Timeout(15.0, connect=10.0)

_TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|mc_|ref$|ref_src$|source$)")
_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


@dataclass
class RawItem:
    external_id: str
    title: str
    url: str
    source: str
    published_at: datetime  # naive UTC
    summary: str = ""
    author: str = ""
    engagement: int = 0
    extra_text: str = ""     # extra words used for topic matching only (tags, repo topics)
    canonical_url: str = field(init=False)

    def __post_init__(self):
        self.title = clean_text(self.title)[:500]
        self.summary = clean_text(self.summary)[:1000]
        self.canonical_url = canonicalize_url(self.url)

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.summary}\n{self.extra_text}"


def make_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def clean_text(value: str | None) -> str:
    return _SPACE.sub(" ", _TAGS.sub(" ", value or "")).strip()


def canonicalize_url(url: str) -> str:
    """Normalise a URL so the same page from two sources deduplicates."""
    parts = urlsplit(url.strip())
    scheme = (parts.scheme or "https").lower()
    if scheme == "http":
        scheme = "https"
    host = parts.netloc.lower().removeprefix("www.").removesuffix(":443").removesuffix(":80")
    path = re.sub(r"/+$", "", parts.path) or ""
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k.lower())))
    return urlunsplit((scheme, host, path, query, ""))


def to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def from_struct_time(st) -> datetime | None:
    """feedparser gives time.struct_time in UTC."""
    if not st:
        return None
    return datetime.fromtimestamp(calendar.timegm(st), tz=timezone.utc).replace(tzinfo=None)


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return to_naive_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None
