import json
import httpx
from sqlmodel import Session, select
from app import explain
from app.explain import clean_citations, explain_trends
from app.models import Trend
from app.pipeline import run_collection
from app.snapshot import export_archive, export_snapshot, import_archive
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine
from app.database import create_db_and_tables
from .fixtures import NOW


def collect(session, client):
    return run_collection(session, ["hackernews", "rss", "arxiv", "github"], now=NOW, client=client)


def test_clean_citations():
    assert clean_citations("Agents are hot [1][9]. Tools too [2].", 3) == "Agents are hot [1]. Tools too [2]."
    assert clean_citations("No sources at all.", 3) is None
    assert clean_citations("Only bad [7].", 3) is None


def test_without_key_writes_labelled_evidence_summary(session, client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    collect(session, client)
    agents = session.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
    assert agents.explanation_model == "evidence-summary"
    assert "[1]" in agents.explanation and agents.explanation_item_ids
    assert explain_trends(session, client) == 0          # cached: evidence unchanged


def test_ai_explanation_with_bad_citations_falls_back(session, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    calls = []

    def handler(request):
        if request.url.host == "api.anthropic.com":
            calls.append(json.loads(request.content))
            text = "Agent frameworks are spreading [1], with new toolkits on GitHub [2] and a stray cite [42]."
            return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})
        from .conftest import handler as base
        return base(request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        collect(session, c)
    agents = session.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
    assert calls and "Evidence (numbered)" in calls[0]["messages"][0]["content"]
    assert agents.explanation_model == "claude-haiku-5-5"
    assert "[42]" not in agents.explanation and "[2]" in agents.explanation


def test_snapshot_and_archive_round_trip(session, client, tmp_path):
    collect(session, client)
    snap = json.loads(export_snapshot(session, tmp_path / "docs").read_text())
    assert snap["stats"]["data_mode"] == "live" and snap["trends"]
    first = snap["trends"][0]
    detail = snap["details"][str(first["id"])]
    assert detail["evidence"] and detail["citations"] and detail["explanation"]
    assert export_archive(session, tmp_path / "items.json") > 0

    fresh = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    create_db_and_tables(fresh)
    with Session(fresh) as s2:
        assert import_archive(s2, tmp_path / "items.json") == export_archive(session, tmp_path / "again.json")
        agents = s2.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
        assert agents.explanation                          # carried over, no re-explaining needed
        assert import_archive(s2, tmp_path / "items.json") == 0   # idempotent


def test_adds_missing_columns_without_wiping_data(tmp_path):
    from sqlalchemy import text
    eng = create_engine(f"sqlite:///{tmp_path}/old.db")
    create_db_and_tables(eng)
    with eng.begin() as conn:
        conn.execute(text('ALTER TABLE trend DROP COLUMN "explanation_key"'))
        conn.execute(text("INSERT INTO collectionrun (source, started_at, fetched, new_items, error) VALUES ('x', '2026-01-01', 1, 1, '')"))
    create_db_and_tables(eng)
    with eng.begin() as conn:
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(trend)"))]
        assert "explanation_key" in cols
        assert conn.execute(text("SELECT count(*) FROM collectionrun")).scalar() == 1


def test_evidence_mixes_sources(session, client):
    collect(session, client)
    agents = session.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
    sources = [i.source for i in explain.evidence_for(session, agents)]
    assert sources[0] == "GitHub" and len(set(sources[:3])) == 3   # not three GitHub repos in a row


def test_cli_prints_results(engine, monkeypatch, capsys, client):
    from app import collect as cli
    monkeypatch.setattr(cli, "engine", engine)
    monkeypatch.setattr(cli, "create_db_and_tables", lambda: None)
    real = cli.run_collection
    monkeypatch.setattr(cli, "run_collection", lambda s, names: real(s, names, now=NOW, client=client))
    assert cli.main(["hackernews", "github"]) == 0
    out = capsys.readouterr().out
    assert "hackernews  6 fetched, 6 new" in out and "github" in out


def test_evidence_reaches_sources_without_engagement(session, client):
    from app.models import SourceItem
    collect(session, client)
    agents = session.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
    # bury arXiv under many high-engagement GitHub items
    from app.models import TrendItemLink
    for k in range(60):
        item = SourceItem(external_id=f"github:x{k}", canonical_url=f"https://github.com/x/{k}", title=f"x/{k} agents",
                          source="GitHub", url=f"https://github.com/x/{k}", engagement=5000 + k, published_at=NOW)
        session.add(item); session.flush()
        session.add(TrendItemLink(trend_id=agents.id, item_id=item.id))
    session.commit()
    assert "arXiv" in {i.source for i in explain.evidence_for(session, agents)}


def _gemini_client(replies):
    """Mock transport: source APIs from conftest, Gemini answers from `replies` in order."""
    from .conftest import handler as base
    calls = []

    def handler(request):
        if request.url.host == "generativelanguage.googleapis.com":
            calls.append(request.url.path)
            status, text = replies[min(len(calls), len(replies)) - 1]
            if status != 200:
                return httpx.Response(status, json={"error": {"message": "quota"}})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})
        return base(request)
    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_gemini_free_tier_paced_and_quota_safe(session, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    sleeps = []
    monkeypatch.setattr(explain.time, "sleep", sleeps.append)

    # first pass: Gemini writes cited explanations, and calls are spaced out
    client, calls = _gemini_client([(200, "Agent toolkits are multiplying [1] and papers follow [2].")])
    with client:
        collect(session, client)
    agents = session.exec(select(Trend).where(Trend.slug == "ai-agents")).one()
    assert agents.explanation_model == "gemini-3.5-flash-lite" and "[1]" in agents.explanation
    assert calls[0].endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert len(sleeps) >= len(calls) - 1 and all(0 < w <= 7 for w in sleeps)
    good = agents.explanation

    # the evidence changes, then the quota runs out: the good explanation must survive
    from app.models import SourceItem, TrendItemLink
    item = SourceItem(external_id="hn:999", canonical_url="https://e.example/new", title="New AI agents framework",
                      source="Hacker News", url="https://e.example/new", engagement=10**6, published_at=NOW)
    session.add(item); session.flush()
    session.add(TrendItemLink(trend_id=agents.id, item_id=item.id)); session.commit()
    client, calls = _gemini_client([(429, "")])
    with client:
        explain_trends(session, client)
    session.refresh(agents)
    assert agents.explanation == good          # not downgraded to a summary
    assert len(calls) == 1                     # stopped calling after the first 429


def test_quota_hit_still_gives_new_trends_a_summary(session, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(explain.time, "sleep", lambda s: None)
    client, calls = _gemini_client([(429, "")])
    with client:
        collect(session, client)
    explained = session.exec(select(Trend).where(Trend.explanation != "")).all()
    assert explained and all(t.explanation_model == "evidence-summary" for t in explained)
    assert len(calls) == 1


def test_grouped_citations_are_split():
    text = "Nvidia news [1, 3, 7], space datacenters [5], tools [2-4] and labs [6 and 8]."
    assert clean_citations(text, 8) == "Nvidia news [1][3][7], space datacenters [5], tools [2][3][4] and labs [6][8]."
    assert clean_citations("Only out of range [9, 12].", 8) is None
    assert clean_citations("Year range [2019-2026] is not a citation [2].", 8) == "Year range [2019-2026] is not a citation [2]."


def test_prompt_carries_real_growth(session, client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    prompts = []

    def handler(request):
        if request.url.host == "api.anthropic.com":
            prompts.append(json.loads(request.content)["messages"][0]["content"])
            return httpx.Response(200, json={"content": [{"type": "text", "text": "Steady interest [1]."}]})
        from .conftest import handler as base
        return base(request)
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        collect(session, c)
    agents_prompt = next(p for p in prompts if "Topic: AI Agents" in p)
    assert "Week-over-week change: +" in agents_prompt and "do not call the topic surging" in agents_prompt


def test_invented_brackets_and_citation_dumps_are_cleaned():
    text = "Mentions rose [UPSTREAM topic data]. Many projects [1][2][3][4][5][6][7][8] and a release [4]."
    assert clean_citations(text, 8) == "Mentions rose. Many projects [1][2][3] and a release [4]."
