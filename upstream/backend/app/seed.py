from sqlmodel import Session, select
from .models import Trend, SourceItem

DEMO_TRENDS = [
    Trend(name="AI Agents", category="Artificial Intelligence",
          summary="Systems that can plan and execute multi-step tasks using tools.",
          momentum=92, mentions=1840, change_percent=38.4),
    Trend(name="Small Language Models", category="Artificial Intelligence",
          summary="Compact models designed for efficient local and specialised inference.",
          momentum=84, mentions=1120, change_percent=24.8),
    Trend(name="AI Coding Tools", category="Developer Tools",
          summary="Tools that assist with code generation, review, testing and maintenance.",
          momentum=81, mentions=965, change_percent=19.2),
    Trend(name="Open Source Robotics", category="Robotics",
          summary="Accessible robotics hardware and software ecosystems gaining contributors.",
          momentum=73, mentions=610, change_percent=15.7),
    Trend(name="Synthetic Data", category="Data & Infrastructure",
          summary="Artificially generated datasets used to train and evaluate models.",
          momentum=67, mentions=420, change_percent=9.6),
]

DEMO_ITEMS = [
    SourceItem(title="A practical guide to building reliable AI agents", source="Hacker News",
               url="https://news.ycombinator.com/", topic="AI Agents"),
    SourceItem(title="Open models and efficient inference are evolving quickly", source="Research",
               url="https://arxiv.org/", topic="Small Language Models"),
    SourceItem(title="New developer workflows for AI-assisted code review", source="GitHub",
               url="https://github.com/trending", topic="AI Coding Tools"),
]


def seed_if_empty(session: Session):
    if not session.exec(select(Trend)).first():
        session.add_all(DEMO_TRENDS)
    if not session.exec(select(SourceItem)).first():
        session.add_all(DEMO_ITEMS)
    session.commit()
