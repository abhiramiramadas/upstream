import httpx
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine
from app.database import create_db_and_tables
from . import fixtures


def handler(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == "hn.algolia.com":
        return httpx.Response(200, json=fixtures.HN_PAGE)
    if host == "export.arxiv.org":
        return httpx.Response(200, content=fixtures.ARXIV_FEED)
    if host == "api.github.com":
        return httpx.Response(200, json=fixtures.GITHUB_PAGE)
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
