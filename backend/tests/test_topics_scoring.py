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
        "rising": [m(1, "Hacker News"), m(2, "arXiv"), m(3, "arXiv"), m(4, "Hacker News"), m(5, "arXiv")],
        "gone": [m(20, "RSS")],
    }
    scores = score_topics(mentions, NOW, all_sources=3)
    assert "gone" not in scores
    assert scores["steady"].change_percent == 0 and not scores["steady"].is_emerging
    rising = scores["rising"]
    assert rising.is_emerging and rising.previous_mentions == 0 and rising.source_count == 2
    assert "5 mentions in the last 7 days vs none" in rising.signal_reason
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


def test_body_text_needs_two_hits_headline_needs_one():
    abstract = "We fine-tune Qwen on a math benchmark and report accuracy."
    assert "open-weight-models" not in match_topics("A new benchmark for theorem proving", abstract)
    assert "open-weight-models" in match_topics("Qwen 3 released", "")
    assert "open-weight-models" in match_topics("A study", "We compare Qwen and Llama checkpoints.")


def test_physics_quantization_is_not_small_models():
    assert "small-language-models" not in match_topics("An algebraic quantization of gravity")
    assert "small-language-models" in match_topics("Post-training quantization for 4-bit LLMs")


def test_world_models_are_their_own_topic():
    slugs = match_topics("World models for robot planning")
    assert "world-models" in slugs and "multimodal-generation" not in slugs


def test_equal_source_weighting_stops_one_big_source_deciding_volume():
    # arXiv publishes 10x more; topic A is 10% of arXiv, topic B is 50% of Hacker News
    mentions = {"a": [m(1, "arXiv")] * 100, "b": [m(1, "Hacker News")] * 50}
    totals = {"arXiv": 1000, "Hacker News": 100}
    weighted = score_topics(mentions, NOW, all_sources=2, source_totals=totals)
    assert weighted["b"].momentum > weighted["a"].momentum
    raw = score_topics(mentions, NOW, all_sources=2)
    assert raw["a"].momentum > raw["b"].momentum


def test_small_counts_cannot_outrank_on_growth_alone():
    mentions = {"tiny": [m(1, "RSS"), m(2, "arXiv"), m(3, "RSS"), m(4, "arXiv"), m(9, "RSS")],          # 4 vs 1
                "solid": [m(1, "RSS")] * 12 + [m(2, "arXiv")] * 12 + [m(9, "RSS")] * 10 + [m(10, "arXiv")] * 10}  # 24 vs 20
    scores = score_topics(mentions, NOW, all_sources=2)
    assert scores["tiny"].change_percent > scores["solid"].change_percent
    assert scores["solid"].momentum > scores["tiny"].momentum
