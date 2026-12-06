from datetime import timedelta
import httpx
from app.collectors import arxiv, github, hackernews, huggingface, rss
from app.collectors.base import canonicalize_url
from .fixtures import NOW

SINCE = NOW - timedelta(days=14)


def test_canonicalize_url_strips_tracking_and_normalises():
    assert canonicalize_url("http://WWW.Example.com/a/?utm_source=x&b=2&a=1#top") == "https://example.com/a?a=1&b=2"
    assert canonicalize_url("https://blog.example.org/mcp/") == canonicalize_url("https://www.blog.example.org/mcp")


def test_hackernews_parses_hits_and_skips_untitled(client):
    items = sorted(hackernews.collect(client, SINCE, until=NOW), key=lambda i: i.external_id)
    assert [i.external_id for i in items] == ["hn:101", "hn:102", "hn:103", "hn:104", "hn:106", "hn:107"]   # each day queried once, no repeats
    ask = items[2]
    assert ask.url == "https://news.ycombinator.com/item?id=103"   # no external link -> discussion
    assert items[0].engagement == 160 and items[0].source == "Hacker News"


def test_rss_filters_old_entries_and_cleans_html(client, monkeypatch):
    monkeypatch.setenv("RSS_FEEDS", "https://feeds.example/rss")
    items = rss.collect(client, SINCE)
    assert [i.title for i in items] == ["Why MCP matters for AI agents", "Quantum computer reaches new qubit record",
                                     "Weekly hardware roundup"]
    assert items[0].summary == "The Model Context Protocol, explained."


def test_rss_one_bad_feed_does_not_sink_the_rest(client):
    items = rss.collect(client, SINCE, feeds=["https://down.example/feed", "https://feeds.example/rss"])
    assert len(items) == 3


def test_arxiv_strips_version_suffix(client):
    items = arxiv.collect(client, SINCE, pause=0)
    assert items[0].external_id == "arxiv:2612.01234"
    assert items[0].url == "https://arxiv.org/abs/2612.01234"
    assert items[0].author == "A. Researcher"


def test_github_uses_topics_for_matching(client):
    items = github.collect(client, SINCE, until=NOW)
    assert items[0].title.startswith("acme/agent-kit")
    assert "mcp" in items[0].extra_text and items[0].engagement == 900


def test_github_drops_malware_bait_and_forkless_star_farms(client):
    names = sorted(i.title.split(" ")[0] for i in github.collect(client, SINCE, until=NOW))
    assert names == ["acme/agent-kit", "acme/fast-wasm", "acme/notes"]   # small forkless repo is fine; bot-starred ones are not


def test_hackernews_queries_each_day_separately():
    seen = []

    def handler(request):
        seen.append(request.url.params["numericFilters"])
        return httpx.Response(200, json={"nbPages": 1, "hits": []})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        hackernews.collect(c, SINCE, until=NOW)
    assert len(seen) == 14 and len(set(seen)) == 14


def test_github_samples_each_week():
    queries = []

    def handler(request):
        queries.append(request.url.params["q"])
        return httpx.Response(200, json={"items": []})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        github.collect(c, SINCE, until=NOW)
    assert queries[0].startswith("created:2026-11-29..2026-12-05") and queries[1].startswith("created:2026-11-22..2026-11-28")


def test_huggingface_papers_use_arxiv_ids_and_models_must_be_new(client):
    items = huggingface.collect(client, SINCE, until=NOW)
    paper, model = items
    assert paper.external_id == "arxiv:2612.01234"                 # same id as the arXiv collector: no double count
    assert paper.url == "https://arxiv.org/abs/2612.01234"
    assert paper.engagement == 45 and "world models" in paper.extra_text
    assert model.external_id == "hf-model:acme/tiny-reasoner-7b"   # the 2019 model and the undated one are dropped
    assert model.title == "acme/tiny-reasoner-7b — text generation"
    assert model.extra_text == "reasoning" and model.engagement == 310


def test_huggingface_paper_merges_into_existing_arxiv_item(session):
    from app.pipeline import store_items, ensure_topics
    from app.collectors.base import RawItem
    from .fixtures import NOW as now
    trends = ensure_topics(session)
    a = RawItem("arxiv:2612.01234", "Agents that plan", "https://arxiv.org/abs/2612.01234", "arXiv", now)
    h = huggingface.parse_paper(fixtures_hf()[0], now.date())
    assert store_items(session, [a], trends) == 1
    assert store_items(session, [h], trends) == 0
    from sqlmodel import select
    from app.models import SourceItem
    (item,) = session.exec(select(SourceItem)).all()
    assert item.source == "arXiv" and item.engagement == 45


def fixtures_hf():
    from .fixtures import HF_PAPERS
    return HF_PAPERS
