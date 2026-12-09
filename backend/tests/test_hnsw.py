import pytest

np = pytest.importorskip("numpy")
from app.hnsw import HNSW, exact_search_many  # noqa: E402


def clustered(n, dim=64, clusters=20, seed=0):
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(clusters, dim))
    return (centres[rng.integers(0, clusters, n)] + rng.normal(scale=0.5, size=(n, dim))).astype("float32")


def recall(found, truth):
    return float(np.mean([len(set(a) & set(b)) / len(b) for a, b in zip(found, truth)]))


def test_recall_against_exact_search():
    X, Q = clustered(1500), clustered(100, seed=1)
    index = HNSW(dim=64, M=12, ef_construction=100, seed=3)
    index.add(X)
    truth, _ = exact_search_many(X, Q, 10)
    found, sims = index.search_many(Q, 10, ef=100)
    assert recall(found, truth) >= 0.95
    assert np.all(np.diff(sims, axis=1) <= 1e-6)          # most similar first


def test_higher_ef_never_hurts_much_and_usually_helps():
    X, Q = clustered(1500, seed=4), clustered(100, seed=5)
    index = HNSW(dim=64, M=8, ef_construction=60, seed=0)
    index.add(X)
    truth, _ = exact_search_many(X, Q, 10)
    low = recall(index.search_many(Q, 10, ef=10)[0], truth)
    high = recall(index.search_many(Q, 10, ef=200)[0], truth)
    assert high >= low and high >= 0.95


def test_every_vector_finds_itself():
    X = clustered(500, seed=6)
    index = HNSW(dim=64, M=8, seed=1)
    index.add(X)
    ids, sims = index.search_many(X, 1, ef=50)
    assert (ids[:, 0] == np.arange(len(X))).mean() >= 0.99
    assert np.allclose(sims[ids[:, 0] == np.arange(len(X)), 0], 1.0, atol=1e-5)


def test_small_and_empty_indexes():
    index = HNSW(dim=4)
    ids, sims = index.search(np.ones(4), k=3)
    assert len(ids) == 0
    index.add(np.eye(4, dtype="float32")[:2])
    ids, sims = index.search_many(np.eye(4, dtype="float32")[:1], k=3)
    assert ids[0].tolist()[:2] == [0, 1] and ids[0, 2] == -1     # padded when k > size


def test_incremental_add_matches_one_shot_quality():
    X, Q = clustered(1000, seed=7), clustered(50, seed=8)
    a = HNSW(dim=64, M=12, ef_construction=100, seed=2)
    for part in np.array_split(X, 5):
        a.add(part)
    truth, _ = exact_search_many(X, Q, 10)
    assert len(a) == 1000 and recall(a.search_many(Q, 10, ef=100)[0], truth) >= 0.95


def test_graph_respects_degree_limits():
    index = HNSW(dim=64, M=6, seed=0)
    index.add(clustered(800, seed=9))
    for node in index.links:
        for layer, nbrs in enumerate(node):
            assert len(nbrs) <= (index.M0 if layer == 0 else index.M)
            assert len(set(nbrs)) == len(nbrs)
