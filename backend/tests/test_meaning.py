from datetime import timedelta
import pytest
from sqlmodel import select
from app.meaning import match_by_meaning
from app.models import SourceItem, Trend, TrendItemLink
from app.pipeline import rematch_all
from .fixtures import NOW

np = pytest.importorskip("numpy")

AGENT_WORDS = ("agent", "agents", "agentic", "assistant", "autonomous", "delegates")
QUANTUM_WORDS = ("quantum", "qubit", "qubits", "superposition", "entangled")


def concept_embedder(texts):
    """Stand-in model: agent-ish and quantum-ish titles land in two regions, the rest anywhere."""
    rng = np.random.default_rng(1)
    a, q = rng.normal(size=64), rng.normal(size=64)
    out = []
    for t in texts:
        words = set(t.lower().replace(",", " ").split())
        if words & set(AGENT_WORDS):
            out.append(a + rng.normal(scale=0.3, size=64))
        elif words & set(QUANTUM_WORDS):
            out.append(q + rng.normal(scale=0.3, size=64))
        else:
            out.append(rng.normal(size=64))
    return np.array(out, dtype="float32")


def random_embedder(texts):
    rng = np.random.default_rng(2)
    return rng.normal(size=(len(texts), 64)).astype("float32")


def seed(session):
    k = 0
    for n in range(40):
        k += 1
        session.add(SourceItem(external_id=f"a{k}", canonical_url=f"u/a{k}", title=f"New AI agents framework release {n}",
                               source="Hacker News", url="u", published_at=NOW - timedelta(days=n % 10)))
        session.add(SourceItem(external_id=f"q{k}", canonical_url=f"u/q{k}", title=f"Quantum computing milestone number {n}",
                               source="arXiv", url="u", published_at=NOW - timedelta(days=n % 10)))
    # paraphrases: no topic phrase, same meaning
    session.add(SourceItem(external_id="p1", canonical_url="u/p1", title="This assistant delegates my errands autonomously",
                           source="Hacker News", url="u", published_at=NOW - timedelta(days=1)))
    session.add(SourceItem(external_id="p2", canonical_url="u/p2", title="Superposition held for an hour in an entangled lab system",
                           source="RSS", url="u", published_at=NOW - timedelta(days=1)))
    session.add(SourceItem(external_id="p3", canonical_url="u/p3", title="My sourdough starter finally works",
                           source="RSS", url="u", published_at=NOW - timedelta(days=1)))
    session.commit()
    rematch_all(session)


def test_paraphrases_are_filed_under_the_right_topic(session):
    seed(session)
    stats = match_by_meaning(session, embed=concept_embedder)
    assert stats["enabled"] and stats["precision"] >= 0.85
    topic = {i.external_id: i.topic for i in session.exec(select(SourceItem)).all()}
    assert topic["p1"] == "AI Agents"
    assert topic["p2"] == "Quantum Computing"
    assert topic["p3"] == ""                                   # unrelated stays unmatched
    vias = {l.via for l in session.exec(select(TrendItemLink).where(TrendItemLink.via == "meaning")).all()}
    assert vias == {"meaning"} and stats["added"] == 2


def test_self_check_switches_matching_off_when_meaning_is_noise(session):
    seed(session)
    stats = match_by_meaning(session, embed=random_embedder)
    assert not stats["enabled"] and stats["added"] == 0
    assert not session.exec(select(TrendItemLink).where(TrendItemLink.via == "meaning")).all()


def test_rematch_clears_meaning_links_before_they_are_recomputed(session):
    seed(session)
    match_by_meaning(session, embed=concept_embedder)
    rematch_all(session)
    assert not session.exec(select(TrendItemLink).where(TrendItemLink.via == "meaning")).all()
    assert session.exec(select(SourceItem).where(SourceItem.external_id == "p1")).one().topic == ""
