"""Runtime settings, read from environment variables (backend/.env is loaded in database.py)."""
import os

DEFAULT_RSS_FEEDS = [
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/index.xml",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",
    "https://simonwillison.net/atom/everything/",
    "https://github.blog/feed/",
]

DEFAULT_ARXIV_CATEGORIES = ["cs.AI", "cs.LG", "cs.CL", "cs.RO", "cs.CR"]


def _list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "")
    items = [x.strip() for x in raw.split(",") if x.strip()]
    return items or default


def rss_feeds() -> list[str]:
    return _list("RSS_FEEDS", DEFAULT_RSS_FEEDS)


def arxiv_categories() -> list[str]:
    return _list("ARXIV_CATEGORIES", DEFAULT_ARXIV_CATEGORIES)


def enabled_sources() -> list[str]:
    return _list("COLLECT_SOURCES", ["hackernews", "rss", "arxiv", "github", "huggingface"])


def github_token() -> str | None:
    return os.getenv("GITHUB_TOKEN") or None


def lookback_days() -> int:
    return int(os.getenv("COLLECT_LOOKBACK_DAYS", "14"))


def collect_interval_minutes() -> int:
    """0 disables the background scheduler."""
    return int(os.getenv("COLLECT_INTERVAL_MINUTES", "0"))


def anthropic_key() -> str | None:
    return os.getenv("ANTHROPIC_API_KEY") or None


def anthropic_model() -> str:
    return os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")


def gemini_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or None


def gemini_model() -> str:
    # Flash-Lite has the roomiest free tier (hundreds of requests a day, ~10 a minute).
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def gemini_min_interval() -> float:
    """Seconds between Gemini calls, to stay under free-tier per-minute limits."""
    return float(os.getenv("GEMINI_MIN_INTERVAL", "7"))


def explain_top_n() -> int:
    """How many trends (by momentum) get an explanation each run; keeps AI cost bounded."""
    return int(os.getenv("EXPLAIN_TOP_N", "12"))


def site_url() -> str:
    """Public dashboard URL, used for links in the alerts feed."""
    return os.getenv("SITE_URL", "https://abhiramiramadas.github.io/upstream/app/")
