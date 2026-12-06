"""Payloads shaped like the real source APIs, so tests never touch the network."""
from datetime import datetime, timedelta

NOW = datetime(2026, 12, 5, 12, 0, 0)


def ts(iso_string: str) -> int:
    from datetime import timezone
    return int(datetime.strptime(iso_string, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())


def iso(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def rfc822(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%a, %d %b %Y %H:%M:%S +0000")


HN_PAGE = {
    "nbPages": 1,
    "hits": [
        {"objectID": "101", "title": "Show HN: An open agent framework for multi-agent workflows",
         "url": "https://example.com/agents?utm_source=hn", "author": "pg", "points": 120,
         "num_comments": 40, "created_at": iso(1)},
        {"objectID": "102", "title": "Model Context Protocol servers are everywhere now",
         "url": "https://blog.example.org/mcp/", "author": "a", "points": 80, "num_comments": 10,
         "created_at": iso(2)},
        {"objectID": "103", "title": "Ask HN: What are you working on?", "url": None, "author": "b",
         "points": 15, "num_comments": 300, "created_at": iso(3)},
        {"objectID": "104", "title": "Agentic coding is changing code review", "url": "https://dev.example/agentic",
         "author": "c", "points": 60, "num_comments": 5, "created_at": iso(10)},
        {"objectID": "107", "title": "Ask HN: Are AI agents ready for production?", "url": None, "author": "d",
         "points": 40, "num_comments": 80, "created_at": iso(2.5)},
        {"objectID": "105", "title": None, "url": "https://x.example", "created_at": iso(1)},
        {"objectID": "106", "title": "Ask HN: Who is hiring?", "url": None, "author": "whoishiring",
         "points": 300, "num_comments": 900, "created_at": iso(13)},
    ],
}

RSS_FEED = f"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Example Tech</title>
<item><title>Why MCP matters for AI agents</title><link>https://www.blog.example.org/mcp</link>
<guid>e-1</guid><pubDate>{rfc822(1.5)}</pubDate><description>&lt;p&gt;The Model Context Protocol, explained.&lt;/p&gt;</description></item>
<item><title>Quantum computer reaches new qubit record</title><link>https://news.example/quantum</link>
<guid>e-2</guid><pubDate>{rfc822(4)}</pubDate></item>
<item><title>Weekly hardware roundup</title><link>https://news.example/roundup</link>
<guid>e-4</guid><pubDate>{rfc822(12)}</pubDate></item>
<item><title>Old news</title><link>https://news.example/old</link><guid>e-3</guid><pubDate>{rfc822(40)}</pubDate></item>
</channel></rss>""".encode()

ARXIV_FEED = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><id>http://arxiv.org/abs/2612.01234v2</id><published>{iso(2)}</published>
<title>Planning with Multi-Agent Systems</title><summary>We study agentic planning for tool use.</summary>
<author><name>A. Researcher</name></author></entry>
<entry><id>http://arxiv.org/abs/2612.05678v1</id><published>{iso(3)}</published>
<title>Error Mitigation for Qubits</title><summary>Quantum error correction on 100 qubits.</summary>
<author><name>B. Physicist</name></author></entry>
<entry><id>http://arxiv.org/abs/2611.09999v1</id><published>{iso(12)}</published>
<title>A Survey of Graph Algorithms</title><summary>Classic results.</summary>
<author><name>C. Theorist</name></author></entry>
</feed>""".encode()

GITHUB_PAGE = {
    "items": [
        {"id": 9001, "full_name": "acme/agent-kit", "html_url": "https://github.com/acme/agent-kit",
         "description": "Toolkit for building AI agents", "stargazers_count": 900, "created_at": iso(2),
         "owner": {"login": "acme"}, "topics": ["mcp", "agents"], "language": "Python", "forks_count": 61},
        {"id": 9002, "full_name": "acme/fast-wasm", "html_url": "https://github.com/acme/fast-wasm",
         "description": None, "stargazers_count": 50, "created_at": iso(5),
         "owner": {"login": "acme"}, "topics": ["webassembly", "rust"], "language": "Rust", "forks_count": 0},
        {"id": 9005, "full_name": "acme/notes", "html_url": "https://github.com/acme/notes",
         "description": "Personal notes app", "stargazers_count": 40, "forks_count": 3, "created_at": iso(12),
         "owner": {"login": "acme"}, "topics": [], "language": "Go"},
        {"id": 9003, "full_name": "bot123/topaz-video-ai-5", "html_url": "https://github.com/bot123/topaz-video-ai-5",
         "description": "Topaz Video AI 5 for Windows 10/11. Upscales video.", "stargazers_count": 330,
         "forks_count": 0, "created_at": iso(2), "owner": {"login": "bot123"}, "topics": ["ai"], "language": "Rust"},
        {"id": 9004, "full_name": "bot456/rust-agent-kit", "html_url": "https://github.com/bot456/rust-agent-kit",
         "description": "AI agents in Rust", "stargazers_count": 340, "forks_count": 0, "created_at": iso(2),
         "owner": {"login": "bot456"}, "topics": [], "language": "Rust"},
    ]
}


HF_PAPERS = [
    {"paper": {"id": "2612.01234", "title": "Agents that plan with world models", "summary": "We study agents.",
               "upvotes": 42, "authors": [{"name": "A. Researcher"}], "ai_keywords": ["world models", "planning"]},
     "publishedAt": "2026-12-04T10:00:00.000Z", "numComments": 3},
    {"paper": {"id": "not-an-arxiv-id", "title": "Skipped"}},
    {"paper": {"id": "2612.05555", "title": ""}},
]

HF_MODELS = [
    {"id": "acme/tiny-reasoner-7b", "likes": 310, "pipeline_tag": "text-generation", "createdAt": "2026-12-01T09:00:00.000Z",
     "tags": ["transformers", "safetensors", "reasoning", "license:apache-2.0", "region:us", "en"]},
    {"id": "old/classic-bert", "likes": 9000, "pipeline_tag": "fill-mask", "createdAt": "2019-01-01T00:00:00.000Z", "tags": []},
    {"id": "broken/no-date", "likes": 5},
]
