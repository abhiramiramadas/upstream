import pytest
import json
from datetime import timedelta
from sqlmodel import Session, select
from app.discover import discover, looks_like_name, terms
from app.history import export_history, import_history, series, update_history
from app.models import SourceItem, TopicDay, Trend, TrendItemLink
from app.pipeline import rematch_all, rescore, run_collection
from app.report import build_report, week_id, write_report_files
from .fixtures import NOW


def add(session, ext, title, source, days_ago, engagement=0):
    item = SourceItem(external_id=ext, canonical_url=f"https://x.example/{ext}", title=title, source=source,
                      url=f"https://x.example/{ext}", engagement=engagement, published_at=NOW - timedelta(days=days_ago))
    session.add(item)
    return item


def seed_two_weeks(session):
    """Every source covers 16 days; a story about 'Zephyr OS' breaks this week."""
    k = 0
    for day in range(16):
        for src in ("Hacker News", "arXiv", "GitHub", "RSS"):
            k += 1
            add(session, f"bg{k}", f"Notes on AI agents and robot learning, part {k}", src, day + 0.5)
    for n, src in enumerate(["Hacker News"] * 4 + ["GitHub"] * 3 + ["RSS"] * 2):
        add(session, f"z{n}", f"Show HN: the new Zephyr OS release is out ({n})" if src == "Hacker News"
            else f"user/repo{n} — Drivers for Zephyr OS boards" if src == "GitHub" else f"Why Zephyr OS matters ({n})",
            src, 1 + n * 0.3, engagement=100 - n)
    add(session, "z-old", "Zephyr OS 3.0 notes", "Hacker News", 10)
    session.commit()
    rematch_all(session)
    rescore(session, NOW)


def test_history_counts_complete_days_and_survives_archive_expiry(session, tmp_path):
    seed_two_weeks(session)
    update_history(session, NOW)
    s = series(session, ["ai-agents"], days=7, now=NOW)
    assert all(v is not None and v >= 4 for v in s["series"]["ai-agents"])   # 4 sources x 1 item a day
    # history outlives the items it came from
    path = tmp_path / "h.json"
    assert export_history(session, path) > 0
    for item in session.exec(select(SourceItem)).all():
        session.delete(item)
    session.exec(TrendItemLink.__table__.delete())
    session.exec(TopicDay.__table__.delete())
    session.commit()
    assert import_history(session, path) > 0
    assert series(session, ["ai-agents"], days=7, now=NOW)["series"]["ai-agents"] == s["series"]["ai-agents"]


def test_history_stops_before_the_slowest_source_is_complete(session):
    seed_two_weeks(session)
    add(session, "late", "AI agents everywhere", "Hacker News", 0.1)   # HN is current, arXiv lags
    for item in session.exec(select(SourceItem).where(SourceItem.source == "arXiv")).all():
        if item.published_at > NOW - timedelta(days=3):
            session.delete(item)
    session.commit()
    update_history(session, NOW)
    days = series(session, ["ai-agents"], days=7, now=NOW)["days"]
    assert days[-1] <= (NOW - timedelta(days=4)).date().isoformat()


def test_discovers_a_new_named_story_and_ignores_generic_words(session):
    seed_two_weeks(session)
    found = discover(session, NOW)
    assert found and found[0].term == "Zephyr"   # shown as written in titles
    assert found[0].mentions >= 9 and set(found[0].sources.split(",")) >= {"Hacker News", "GitHub"}
    assert all(d.term not in ("notes", "part", "agents") for d in found)


def test_name_test_ignores_forced_capitals():
    def item(title, source="Hacker News"):
        return SourceItem(external_id=title, canonical_url=title, title=title, source=source, url="u")
    assert looks_like_name("laravel", [item("Laravel for COBOL"), item("Starter kits for Laravel"), item("Why Laravel Go")])
    assert not looks_like_name("reader", [item("A universal reader for tapes"), item("Reader mode in browsers"),
                                          item("Is an AI Agent a Medical Reader?", "arXiv")])
    assert "zephyr kernel" in terms("the new zephyr kernel release")


def test_weekly_report(session, tmp_path):
    seed_two_weeks(session)
    discover(session, NOW)
    update_history(session, NOW)
    report = build_report(session, NOW)
    assert report["week"] == week_id(NOW.date()) == "2026-W49"
    assert report["period_start"] == "2026-11-30" and report["period_end"] == "2026-12-06"
    assert report["top_trends"] and report["discoveries"][0]["term"] == "Zephyr"
    assert report["summary_model"] == "evidence-summary" and "led the week" in report["summary"]
    write_report_files(report, tmp_path)
    write_report_files({**report, "week": "2026-W48", "period_start": "2026-11-23", "period_end": "2026-11-29"}, tmp_path)
    index = json.loads((tmp_path / "index.json").read_text())
    assert [r["week"] for r in index] == ["2026-W49", "2026-W48"]


def test_alerts_feed_announces_each_event_once(session, tmp_path):
    import xml.etree.ElementTree as ET
    from app.alerts import update_feed
    seed_two_weeks(session)
    discover(session, NOW)
    first = update_feed(session, tmp_path, NOW)
    assert first >= 1
    assert update_feed(session, tmp_path, NOW + timedelta(hours=6)) == 0          # same week: nothing new
    rss = ET.parse(tmp_path / "alerts.xml").getroot()
    items = rss.findall("./channel/item")
    assert len(items) == first and any("Zephyr" in i.findtext("title") for i in items)
    assert len({i.findtext("guid") for i in items}) == len(items)
    # next week the same story can be announced again, as a new event
    assert update_feed(session, tmp_path, NOW + timedelta(days=7)) >= 1


def _meaning_embedder(texts):
    """Stand-in for the real model: travel-agent titles get nearby vectors even with no shared words;
    everything else gets its own random direction."""
    import numpy as np
    rng = np.random.default_rng(0)
    travel = ("flight", "trip", "travel", "itinerary", "hotel", "vacation", "airline")
    base = rng.normal(size=64)
    out = []
    for t in texts:
        if any(w in t for w in travel):
            out.append(base + rng.normal(scale=0.35, size=64))   # related, but distinct works (~0.85-0.9)
        else:
            out.append(rng.normal(size=64))
    return np.array(out, dtype="float32")


def test_semantic_groups_by_meaning_and_needs_growth(session):
    import pytest
    pytest.importorskip("numpy")
    from app.semantic import semantic_discover
    seed_two_weeks(session)
    titles = [("Hacker News", "Show HN: an assistant that books your whole trip itinerary"),
              ("Hacker News", "Letting software plan my vacation end to end"),
              ("GitHub", "acme/wayfarer — autonomous travel planner that books flights"),
              ("GitHub", "acme/jetset — hotel and flight booking for your agent"),
              ("RSS", "Airlines are bracing for bots that buy tickets"),
              ("Hacker News", "I let a bot pick my flight and hotel"),
              ("arXiv", "Evaluating automated itinerary planning in the wild")]
    for n, (src, title) in enumerate(titles):
        add(session, f"travel{n}", title, src, 1 + n * 0.4)
    add(session, "travel-old", "A travel blog from last spring", "Hacker News", 9)   # one similar item the week before
    session.commit()
    rematch_all(session)
    discover(session, NOW)
    found = semantic_discover(session, NOW, embed=_meaning_embedder)
    assert len(found) == 1
    d = found[0]
    assert d.kind == "meaning" and d.mentions == 7 and d.previous_mentions == 1
    assert set(d.sources.split(",")) >= {"Hacker News", "GitHub"}


def test_semantic_skipped_without_model(session, monkeypatch):
    from app import semantic
    monkeypatch.setattr(semantic, "default_embedder", lambda: None)
    seed_two_weeks(session)
    assert semantic.semantic_discover(session, NOW) == []


def test_paper_and_its_repo_are_one_source():
    np = pytest.importorskip("numpy")
    from app.semantic import independent_sources
    def item(src, days):
        return SourceItem(external_id=f"{src}{days}", canonical_url=f"u{src}{days}", title="t", source=src, url="u",
                          published_at=NOW - timedelta(days=days))
    v = np.eye(4, dtype="float32")
    mirror = v.copy(); mirror[1] = v[0]           # item 1 (the repo) is a copy of item 0 (the paper)
    items = [item("arXiv", 3), item("GitHub", 2), item("arXiv", 1), item("arXiv", 1.5)]
    assert independent_sources(items, mirror) == {"arXiv"}
    assert independent_sources(items, v) == {"arXiv", "GitHub"}


def test_open_data_csvs(session, tmp_path):
    import csv
    from app.opendata import export_csv
    seed_two_weeks(session)
    discover(session, NOW)
    update_history(session, NOW)
    import app.opendata as od
    od.utcnow = lambda: NOW
    counts = export_csv(session, tmp_path)
    assert counts["trends.csv"] > 0 and counts["items.csv"] > 0 and counts["history.csv"] > 0
    rows = list(csv.DictReader(open(tmp_path / "trends.csv", encoding="utf-8")))
    assert {"slug", "momentum", "change_percent", "emerging"} <= set(rows[0])
    disc = list(csv.DictReader(open(tmp_path / "discoveries.csv", encoding="utf-8")))
    assert disc[0]["term"] == "Zephyr" and disc[0]["example_url"].startswith("https://")
