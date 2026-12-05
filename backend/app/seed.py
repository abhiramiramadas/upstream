"""Illustrative starter data, shown only until the first live collection."""
from datetime import timedelta
from sqlmodel import Session, select
from .models import SourceItem, Trend, TrendItemLink, utcnow
from .pipeline import ensure_topics, has_live_data

DEMO_SCORES = {
    # slug: (momentum, mentions, change_percent)
    "ai-agents": (92, 1840, 38.4),
    "small-language-models": (84, 1120, 24.8),
    "ai-coding-tools": (81, 965, 19.2),
    "open-source-robotics": (73, 610, 15.7),
    "synthetic-data": (67, 420, 9.6),
}

DEMO_ITEMS = [
    ("A practical guide to building reliable AI agents", "Hacker News", "https://news.ycombinator.com/", "ai-agents"),
    ("Open models and efficient inference are evolving quickly", "arXiv", "https://arxiv.org/", "small-language-models"),
    ("New developer workflows for AI-assisted code review", "GitHub", "https://github.com/trending", "ai-coding-tools"),
]


def seed_if_empty(session: Session) -> None:
    trends = ensure_topics(session)
    if has_live_data(session) or session.exec(select(SourceItem.id)).first():
        return
    for slug, (momentum, mentions, change) in DEMO_SCORES.items():
        t = trends[slug]
        t.momentum, t.mentions, t.change_percent, t.source_count, t.is_demo = momentum, mentions, change, 3, True
    now = utcnow()
    for i, (title, source, url, slug) in enumerate(DEMO_ITEMS):
        item = SourceItem(external_id=f"demo:{i}", canonical_url=f"demo://{i}", title=title, source=source,
                          url=url, topic=trends[slug].name, is_demo=True, published_at=now - timedelta(hours=i))
        session.add(item)
        session.flush()
        session.add(TrendItemLink(trend_id=trends[slug].id, item_id=item.id))
    session.commit()
