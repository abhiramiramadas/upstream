from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app import main as main_module
from app.database import get_session
from app.collectors import COLLECTORS
from app.models import SourceItem, Trend
from app.pipeline import run_collection
from app.seed import seed_if_empty
from .fixtures import NOW


def collect_all(session, client, **kw):
    return run_collection(session, ["hackernews", "rss", "arxiv", "github"], now=NOW, client=client, **kw)


def test_dedupes_same_page_across_sources(session, client):
    collect_all(session, client)
    items = session.exec(select(SourceItem)).all()
    # the MCP post appears on HN and in RSS with different URL spellings: stored once
    assert sum("blog.example.org/mcp" in i.canonical_url for i in items) == 1
    runs = collect_all(session, client)              # second run: nothing new
    assert all(r.new_items == 0 and not r.error for r in runs)


def test_failing_source_is_recorded_not_fatal(session, client):
    def broken(client, since):
        raise TimeoutError("source timed out")
    runs = run_collection(session, ["hackernews", "broken"], now=NOW, client=client,
                          collectors={**COLLECTORS, "broken": broken})
    assert runs[0].new_items == 6 and runs[1].error == "TimeoutError: source timed out"


def test_demo_data_is_replaced_by_live_data(session, client):
    seed_if_empty(session)
    assert session.exec(select(SourceItem).where(SourceItem.is_demo == True)).all()  # noqa: E712
    collect_all(session, client)
    assert not session.exec(select(SourceItem).where(SourceItem.is_demo == True)).all()  # noqa: E712
    agents = session.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
    assert not agents.is_demo and agents.mentions >= 4 and agents.is_emerging
    assert "Hacker News" in agents.signal_reason


def make_api(engine):
    def override():
        with Session(engine) as s:
            yield s
    main_module.app.dependency_overrides[get_session] = override
    return TestClient(main_module.app)


def test_api_demo_then_live(engine, client, monkeypatch):
    with Session(engine) as s:
        seed_if_empty(s)
    api = make_api(engine)
    assert api.get("/api/stats").json()["data_mode"] == "demo"
    assert api.get("/api/trends").json()[0]["name"] == "AI Agents"

    def fake_run(session, names):
        return run_collection(session, names, now=NOW, client=client)
    monkeypatch.setattr(main_module, "run_collection", fake_run)
    runs = api.post("/api/collect").json()
    assert {r["source"] for r in runs} == {"hackernews", "rss", "arxiv", "github", "huggingface"}
    assert api.post("/api/collect?sources=myspace").status_code == 400

    stats = api.get("/api/stats").json()
    assert stats["data_mode"] == "live" and stats["signals_collected"] >= 9 and stats["data_sources"] == 5
    assert stats["source_names"] == ["GitHub", "Hacker News", "Hugging Face", "RSS", "arXiv"]
    trends = api.get("/api/trends").json()
    assert trends and all(t["mentions"] or t["previous_mentions"] for t in trends)
    signals = api.get("/api/signals").json()
    assert any(s["slug"] == "ai-agents" for s in signals)
    detail = api.get(f"/api/trends/{signals[0]['id']}").json()
    assert detail["evidence"] and detail["updated_at"].endswith("Z")
    assert len(api.get("/api/activity?days=7").json()) == 7
    assert api.get("/api/runs").json()[0]["source"] == "huggingface"
    main_module.app.dependency_overrides.clear()


def test_github_language_is_not_a_topic(client):
    from app.collectors import github
    from datetime import timedelta
    wasm = next(i for i in github.collect(client, NOW - timedelta(days=14), until=NOW) if "fast-wasm" in i.title)
    assert wasm.extra_text == "webassembly"   # language field and language-name topic tag both dropped


def test_topic_edits_apply_to_history(session, client, monkeypatch):
    from app import pipeline, topics
    collect_all(session, client)
    quantum = session.exec(select(Trend).where(Trend.slug == "quantum-computing")).one()
    assert quantum.mentions > 0
    # drop every quantum phrase: a re-match must remove the old links
    monkeypatch.setitem(topics._PATTERNS, "quantum-computing", [])
    pipeline.rematch_all(session)
    pipeline.rescore(session, NOW)
    session.refresh(quantum)
    assert quantum.mentions == 0
