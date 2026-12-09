"""Topic matching by meaning: file items under existing topics when they use different words.

Keyword matching is precise but misses paraphrases ("a model that fixes its own pull
requests" is AI coding, with none of the phrases). For every item no phrase matched,
we look at its K nearest keyword-matched items in embedding space. It joins a topic
only when VOTES of those K neighbours carry that topic and they are close
(mean similarity >= MIN_SIMILARITY): a conservative rule, so new links are rare but right.

Self-check every run: a sample of keyword-matched items is classified the same way with
its label hidden. If agreement with the keywords falls below MIN_PRECISION, meaning
matches are skipped for that run, so a model change or odd week can't degrade scores.
"""
from collections import Counter
import logging
import os
import random
from sqlmodel import Session, select
from .models import SourceItem, Trend, TrendItemLink
from .semantic import embed_items

log = logging.getLogger("upstream.meaning")
K = 10
VOTES = 6
MIN_SIMILARITY = 0.80
MIN_PRECISION = 0.85
CHECK_SAMPLE = 800
# Exact search is one matrix multiply and wins at today's archive size (see
# benchmarks/hnsw.md); the from-scratch HNSW index takes over past this many labelled items.
HNSW_MIN_ITEMS = int(os.environ.get("UPSTREAM_HNSW_MIN_ITEMS", 200_000))
HNSW_EF = 128


def _nearest(queries, labelled, k, index=None, exclude=None):
    """Top-k labelled neighbours per query -> (ids, sims), each (n, k).
    Exact (one matrix multiply) by default; the HNSW index when one is passed.
    `exclude[r]` is a labelled id query r may not count as a neighbour (itself, in the self-check)."""
    import numpy as np
    if index is not None:
        ids, sims = index.search_many(queries, k + (exclude is not None), ef=HNSW_EF)
        if exclude is not None:
            keep = ids != np.asarray(exclude)[:, None]
            ids = np.array([row[m][:k] for row, m in zip(ids, keep)])
            sims = np.array([row[m][:k] for row, m in zip(sims, keep)])
        return ids, sims
    out_ids, out_sims = [], []
    for start in range(0, len(queries), 2000):   # keep the similarity matrix small
        sims = queries[start:start + 2000] @ labelled.T
        if exclude is not None:
            sims[np.arange(len(sims)), exclude[start:start + 2000]] = -1.0
        top = np.argpartition(-sims, k, axis=1)[:, :k]
        out_ids.append(top)
        out_sims.append(np.take_along_axis(sims, top, 1))
    return np.concatenate(out_ids), np.concatenate(out_sims)


def _classify(ids, sims, label_sets):
    """For each row of neighbour ids/similarities: best topic slug or None."""
    out = []
    for row_ids, row_sims in zip(ids, sims):
        votes: Counter = Counter()
        close: dict[str, list[float]] = {}
        for j, s in zip(row_ids, row_sims):
            if j < 0:
                continue
            for slug in label_sets[j]:
                votes[slug] += 1
                close.setdefault(slug, []).append(float(s))
        best = None
        if votes:
            slug, n = votes.most_common(1)[0]
            if n >= VOTES and sum(close[slug]) / len(close[slug]) >= MIN_SIMILARITY:
                best = slug
        out.append(best)
    return out


def build_index(labelled_vectors):
    """HNSW over the labelled items once there are enough of them for it to pay off."""
    if len(labelled_vectors) < HNSW_MIN_ITEMS:
        return None
    from .hnsw import HNSW
    index = HNSW(dim=labelled_vectors.shape[1], M=16, ef_construction=200, seed=42)
    index.add(labelled_vectors)
    return index


def match_by_meaning(session: Session, embed=None) -> dict:
    """Add meaning links for unmatched items. Returns stats (also logged)."""
    import numpy as np
    items = session.exec(select(SourceItem).where(SourceItem.is_demo == False)).all()  # noqa: E712
    trends = {t.id: t for t in session.exec(select(Trend)).all()}
    links: dict[int, set[str]] = {}
    for trend_id, item_id in session.exec(select(TrendItemLink.trend_id, TrendItemLink.item_id)
                                          .where(TrendItemLink.via == "keyword")).all():
        links.setdefault(item_id, set()).add(trends[trend_id].slug)
    labelled = [i for i in items if i.id in links]
    unlabelled = [i for i in items if i.id not in links]
    stats = {"labelled": len(labelled), "unlabelled": len(unlabelled), "added": 0, "precision": None, "enabled": False}
    if len(labelled) < K * 5 or not unlabelled:
        return stats
    vectors = embed_items(labelled + unlabelled, embed)
    if vectors is None:
        return stats
    lab, unl = vectors[:len(labelled)], vectors[len(labelled):]
    label_sets = [links[i.id] for i in labelled]

    # self-check: hide the keyword label of a sample and see if meaning agrees
    rng = random.Random(42)
    sample = rng.sample(range(len(labelled)), min(CHECK_SAMPLE, len(labelled)))
    index = build_index(lab)
    stats["search"] = "hnsw" if index is not None else "exact"
    guesses = _classify(*_nearest(lab[sample], lab, K, index, exclude=np.array(sample)), label_sets)
    fired = [(g, label_sets[s]) for g, s in zip(guesses, sample) if g]
    precision = sum(g in truth for g, truth in fired) / len(fired) if fired else 0.0
    stats.update(precision=round(precision, 3), check_fired=len(fired), check_sample=len(sample))
    if precision < MIN_PRECISION:
        log.warning("meaning matching skipped: self-check agreement %.2f < %.2f", precision, MIN_PRECISION)
        return stats
    stats["enabled"] = True

    by_slug = {t.slug: t for t in trends.values()}
    added = Counter()
    for item, slug in zip(unlabelled, _classify(*_nearest(unl, lab, K, index), label_sets)):
        if slug:
            session.add(TrendItemLink(trend_id=by_slug[slug].id, item_id=item.id, via="meaning"))
            item.topic = by_slug[slug].name
            added[slug] += 1
    session.commit()
    stats["added"] = sum(added.values())
    stats["by_topic"] = dict(added.most_common())
    log.info("meaning matching: %s", stats)
    examples = [i for i in unlabelled if i.topic][:12]
    for i in examples:
        log.info("  by meaning -> %s: %s", i.topic, i.title[:90])
    return stats
