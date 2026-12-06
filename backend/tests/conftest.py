import re
import httpx
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine
from app.database import create_db_and_tables
from . import fixtures


def _hn(request):
    """Honour created_at_i bounds like Algolia does."""
    lo, hi = 0, 10**12
    for part in request.url.params["numericFilters"].split(","):
        if part.startswith("created_at_i>") and not part.startswith("created_at_i>="):
            lo = int(part.split(">")[1])
        elif part.startswith("created_at_i<="):
            hi = int(part.split("<=")[1])
    hits = [h for h in fixtures.HN_PAGE["hits"] if lo < fixtures.ts(h["created_at"]) <= hi]
    return httpx.Response(200, json={"nbPages": 1, "hits": hits})


def _github(request):
    created = re.search(r"created:(\S+)\.\.(\S+)", request.url.params["q"])
    start, end = created.group(1), created.group(2)
    items = [r for r in fixtures.GITHUB_PAGE["items"] if start <= r["created_at"][:10] <= end]
    return httpx.Response(200, json={"items": items})


def handler(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == "hn.algolia.com":
        return _hn(request)
    if host == "export.arxiv.org":
        if int(request.url.params.get("start", 0)) > 0:
            return httpx.Response(200, content=b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>')
        return httpx.Response(200, content=fixtures.ARXIV_FEED)
    if host == "api.github.com":
        return _github(request)
    if host == "huggingface.co":
        if request.url.path == "/api/daily_papers":
            if request.url.params["date"] == fixtures.NOW.date().isoformat():
                return httpx.Response(200, json=fixtures.HF_PAPERS)
            return httpx.Response(404)
        return httpx.Response(200, json=fixtures.HF_MODELS)
    if host == "feeds.example":
        return httpx.Response(200, content=fixtures.RSS_FEED)
    if host == "down.example":
        return httpx.Response(503)
    return httpx.Response(404)


@pytest.fixture
def client():
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        yield c


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setenv("RSS_FEEDS", "https://feeds.example/rss")
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    create_db_and_tables(eng)
    return eng


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s
