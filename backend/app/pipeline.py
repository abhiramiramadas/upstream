"""Collection → storage → topic linking → scoring."""
from datetime import datetime, timedelta
import logging
import threading
from typing import Callable, Iterable
import httpx
from sqlalchemy import func
from sqlmodel import Session, delete, select
from . import config
from .collectors import COLLECTORS
from .collectors.base import RawItem, make_client
from .models import CollectionRun, SourceItem, Trend, TrendItemLink, utcnow
from .scoring import Mention, WINDOW_DAYS, score_topics
from .topics import BY_SLUG, TOPICS, match_topics

log = logging.getLogger("upstream.pipeline")
_lock = threading.Lock()


class CollectionBusy(RuntimeError):
    pass


def ensure_topics(session: Session) -> dict[str, Trend]:
    """Make sure every defined topic has a Trend row; return them by slug."""
    existing = {t.slug: t for t in session.exec(select(Trend)).all()}
    for topic in TOPICS:
        trend = existing.get(topic.slug)
        if trend is None:
            trend = Trend(slug=topic.slug, name=topic.name, category=topic.category, summary=topic.summary)
            session.add(trend)
            existing[topic.slug] = trend
        elif not trend.is_demo:
            trend.name, trend.category, trend.summary = topic.name, topic.category, topic.summary
    session.commit()
    return existing


def has_live_data(session: Session) -> bool:
    return session.exec(select(SourceItem.id).where(SourceItem.is_demo == False)).first() is not None  # noqa: E712


def clear_demo_data(session: Session) -> None:
    demo_ids = session.exec(select(SourceItem.id).where(SourceItem.is_demo == True)).all()  # noqa: E712
    if demo_ids:
        session.exec(delete(TrendItemLink).where(TrendItemLink.item_id.in_(demo_ids)))
        session.exec(delete(SourceItem).where(SourceItem.id.in_(demo_ids)))
    for trend in session.exec(select(Trend).where(Trend.is_demo == True)).all():  # noqa: E712
        topic = BY_SLUG.get(trend.slug)
        if topic:
            trend.name, trend.category, trend.summary = topic.name, topic.category, topic.summary
        trend.is_demo = False
    session.commit()


def store_items(session: Session, raw_items: Iterable[RawItem], trends: dict[str, Trend]) -> int:
    """Insert items not seen before (by external id or canonical URL). Returns the number added."""
    added = 0
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    for raw in raw_items:
        if raw.external_id in seen_ids or raw.canonical_url in seen_urls:
            continue
        seen_ids.add(raw.external_id)
        seen_urls.add(raw.canonical_url)
        existing = session.exec(select(SourceItem).where(
            (SourceItem.external_id == raw.external_id) | (SourceItem.canonical_url == raw.canonical_url)
        )).first()
        if existing:
            if raw.engagement > existing.engagement:   # points and stars keep climbing
                existing.engagement = raw.engagement
            if len(raw.summary) > len(existing.summary):
                existing.summary = raw.summary
            # a second source may describe the same page with words the first lacked
            extra = " ".join(x for x in (raw.title if raw.title != existing.title else "", raw.extra_text) if x)
            if extra and extra not in existing.tags:
                existing.tags = f"{existing.tags} {extra}".strip()[:2000]
            continue
        slugs = match_topics(raw.headline, raw.summary)
        item = SourceItem(
            external_id=raw.external_id, canonical_url=raw.canonical_url, title=raw.title,
            source=raw.source, url=raw.url, summary=raw.summary, author=raw.author,
            engagement=raw.engagement, published_at=raw.published_at, tags=raw.extra_text,
            topic=trends[slugs[0]].name if slugs else "",
        )
        session.add(item)
        session.flush()
        for slug in slugs:
            session.add(TrendItemLink(trend_id=trends[slug].id, item_id=item.id))
        added += 1
    session.commit()
    return added


def rematch_all(session: Session) -> int:
    """Recompute every item's topic links from its stored text.

    Runs before each rescore, so edits to TOPICS (or to the matching rules)
    apply to history as well as to new items. Returns the number of links.
    """
    trends = ensure_topics(session)
    session.exec(delete(TrendItemLink))
    links = 0
    for item in session.exec(select(SourceItem).where(SourceItem.is_demo == False)).all():  # noqa: E712
        slugs = match_topics(f"{item.title}\n{item.tags}", item.summary)
        item.topic = trends[slugs[0]].name if slugs else ""
        for slug in slugs:
            session.add(TrendItemLink(trend_id=trends[slug].id, item_id=item.id))
            links += 1
    session.commit()
    return links


def rescore(session: Session, now: datetime | None = None) -> None:
    if not has_live_data(session):
        return
    now = now or utcnow()
    since = now - timedelta(days=2 * WINDOW_DAYS)
    trends = ensure_topics(session)
    by_id = {t.id: t for t in trends.values()}
    rows = session.exec(
        select(TrendItemLink.trend_id, SourceItem.published_at, SourceItem.source)
        .join(SourceItem, SourceItem.id == TrendItemLink.item_id)
        .where(SourceItem.published_at > since, SourceItem.is_demo == False)  # noqa: E712
    ).all()
    mentions: dict[str, list[Mention]] = {}
    for trend_id, published_at, source in rows:
        mentions.setdefault(by_id[trend_id].slug, []).append(Mention(published_at, source))
    active_sources = session.exec(
        select(SourceItem.source).where(SourceItem.published_at > now - timedelta(days=WINDOW_DAYS),
                                        SourceItem.is_demo == False).distinct()  # noqa: E712
    ).all()
    coverage = dict(session.exec(
        select(SourceItem.source, func.min(SourceItem.published_at))
        .where(SourceItem.is_demo == False).group_by(SourceItem.source)  # noqa: E712
    ).all())
    source_totals = dict(session.exec(
        select(SourceItem.source, func.count())
        .where(SourceItem.published_at > now - timedelta(days=WINDOW_DAYS), SourceItem.published_at <= now,
               SourceItem.is_demo == False).group_by(SourceItem.source)  # noqa: E712
    ).all())
    scores = score_topics(mentions, now, len(active_sources), coverage, source_totals)
    for trend in trends.values():
        s = scores.get(trend.slug)
        trend.momentum = s.momentum if s else 0
        trend.mentions = s.mentions if s else 0
        trend.previous_mentions = s.previous_mentions if s else 0
        trend.compared_mentions = s.compared_mentions if s else 0
        trend.change_percent = s.change_percent if s else 0.0
        trend.source_count = s.source_count if s else 0
        trend.is_emerging = s.is_emerging if s else False
        trend.signal_reason = s.signal_reason if s else ""
        trend.updated_at = now
    session.commit()


def run_collection(
    session: Session,
    sources: list[str] | None = None,
    now: datetime | None = None,
    collectors: dict[str, Callable] | None = None,
    client: httpx.Client | None = None,
) -> list[CollectionRun]:
    """Collect from each source, store new items, then rescore. One failing source doesn't stop the rest."""
    if not _lock.acquire(blocking=False):
        raise CollectionBusy("A collection is already running")
    try:
        collectors = collectors or COLLECTORS
        names = [s for s in (sources or config.enabled_sources()) if s in collectors]
        now = now or utcnow()
        since = now - timedelta(days=config.lookback_days())
        trends = ensure_topics(session)
        own_client = client is None
        client = client or make_client()
        runs: list[CollectionRun] = []
        try:
            for name in names:
                run = CollectionRun(source=name, started_at=utcnow())
                try:
                    raw = collectors[name](client, since)
                    run.fetched = len(raw)
                    if raw and not has_live_data(session):
                        clear_demo_data(session)
                    run.new_items = store_items(session, raw, trends)
                except Exception as exc:  # recorded, never silently dropped
                    session.rollback()
                    run.error = f"{exc.__class__.__name__}: {exc}"[:500]
                    log.warning("collector %s failed: %s", name, run.error)
                run.finished_at = utcnow()
                session.add(run)
                session.commit()
                session.refresh(run)
                runs.append(run)
            if has_live_data(session):
                rematch_all(session)
                try:
                    from .meaning import match_by_meaning
                    match_by_meaning(session)
                except Exception:   # optional: never fail a collection over it
                    session.rollback()
                    log.exception("meaning matching failed")
            rescore(session, now)
            try:
                from .explain import explain_trends
                explain_trends(session, client)
            except Exception:  # explanations are a bonus; never fail a collection over them
                session.rollback()
                log.exception("explanations failed")
            if has_live_data(session):
                analyse(session, now)
        finally:
            if own_client:
                client.close()
        return runs
    finally:
        _lock.release()


def analyse(session: Session, now: datetime | None = None) -> None:
    """History, discoveries and this week's report. Each step is independent and best-effort."""
    from .discover import discover
    from .history import update_history
    from .report import build_report, save_report
    from .semantic import semantic_discover
    for name, step in (("history", lambda: update_history(session, now)),
                       ("discoveries", lambda: discover(session, now)),
                       ("semantic discoveries", lambda: semantic_discover(session, now)),
                       ("report", lambda: save_report(session, build_report(session, now)))):
        try:
            step()
        except Exception:
            session.rollback()
            log.exception("%s failed", name)
