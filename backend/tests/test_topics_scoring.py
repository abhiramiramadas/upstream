from datetime import timedelta
from app.scoring import Mention, score_topics
from app.topics import match_topics
from .fixtures import NOW


def test_matching_uses_word_boundaries_and_case_rules():
    assert "ai-agents" in match_topics("Agentic workflows are here")
    assert match_topics("A trusty old crowbar") == []                 # "rust" inside a word
    assert "rag" in match_topics("Building RAG pipelines")
    assert "rag" not in match_topics("an old rag doll")             # acronym is case-sensitive
    assert match_topics("CSS alignment tricks") == []


def test_strongest_topic_first():
    assert match_topics("AI agents with agentic multi-agent planning on a GPU")[0] == "ai-agents"


def m(days_ago, source):
    return Mention(NOW - timedelta(days=days_ago), source)


def test_growth_beats_raw_popularity_and_flags_emerging():
    mentions = {
        # big but flat: 10 this week, 10 last week, one source
        "steady": [m(1, "RSS")] * 10 + [m(9, "RSS")] * 10,
        # small but new: 4 this week from two sources, none before
        "rising": [m(1, "Hacker News"), m(2, "arXiv"), m(3, "arXiv"), m(4, "Hacker News")],
        "gone": [m(20, "RSS")],
    }
    scores = score_topics(mentions, NOW, all_sources=3)
    assert "gone" not in scores
    assert scores["steady"].change_percent == 0 and not scores["steady"].is_emerging
    rising = scores["rising"]
    assert rising.is_emerging and rising.previous_mentions == 0 and rising.source_count == 2
    assert "4 mentions in the last 7 days vs none" in rising.signal_reason
    assert 0 <= rising.momentum <= 100


def test_single_source_spike_is_not_emerging():
    scores = score_topics({"x": [m(1, "RSS")] * 6}, NOW, all_sources=2)
    assert not scores["x"].is_emerging


def test_missing_history_is_not_mistaken_for_growth():
    # a fresh database: HN only reaches back 3 days, so "last week" is empty for it
    mentions = {"x": [m(1, "Hacker News"), m(2, "Hacker News"), m(2, "arXiv"), m(3, "arXiv"), m(1, "Hacker News")]}
    coverage = {"Hacker News": NOW - timedelta(days=3), "arXiv": NOW - timedelta(days=4)}
    score = score_topics(mentions, NOW, all_sources=2, coverage=coverage)["x"]
    assert not score.is_emerging and score.change_percent == 0 and score.mentions == 5


def test_partial_history_is_scaled_to_a_full_week():
    # arXiv covers only the last 3.5 days of the previous week: its 2 mentions there count as 4
    mentions = {"x": [m(1, "arXiv")] * 4 + [m(1, "RSS")] * 4 + [m(8, "arXiv")] * 2 + [m(9, "RSS")] * 2}
    coverage = {"arXiv": NOW - timedelta(days=10.5), "RSS": NOW - timedelta(days=30)}
    score = score_topics(mentions, NOW, all_sources=2, coverage=coverage)["x"]
    assert score.previous_mentions == 6 and score.change_percent == 33.3 and not score.is_emerging
