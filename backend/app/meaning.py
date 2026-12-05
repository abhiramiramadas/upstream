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


def _classify(sims, label_sets, slug_of, exclude_self=None):
    """For each row of `sims` (item x labelled items): best topic slug or None."""
    import numpy as np
    out = []
    for r in range(sims.shape[0]):
        row = sims[r].copy()
        if exclude_self is not None:
            row[exclude_self[r]] = -1.0
        top = np.argpartition(-row, K)[:K]
        votes: Counter = Counter()
        close: dict[str, list[float]] = {}
        for j in top:
            for slug in label_sets[j]:
                votes[slug] += 1
                close.setdefault(slug, []).append(float(row[j]))
        best = None
        if votes:
            slug, n = votes.most_common(1)[0]
            if n >= VOTES and sum(close[slug]) / len(close[slug]) >= MIN_SIMILARITY:
                best = slug
        out.append(best)
    return out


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
    guesses = _classify(lab[sample] @ lab.T, label_sets, None, exclude_self=sample)
    fired = [(g, label_sets[s]) for g, s in zip(guesses, sample) if g]
    precision = sum(g in truth for g, truth in fired) / len(fired) if fired else 0.0
    stats.update(precision=round(precision, 3), check_fired=len(fired), check_sample=len(sample))
    if precision < MIN_PRECISION:
        log.warning("meaning matching skipped: self-check agreement %.2f < %.2f", precision, MIN_PRECISION)
        return stats
    stats["enabled"] = True

    by_slug = {t.slug: t for t in trends.values()}
    added = Counter()
    for start in range(0, len(unlabelled), 2000):   # keep the similarity matrix small
        chunk = unl[start:start + 2000]
        for item, slug in zip(unlabelled[start:start + 2000], _classify(chunk @ lab.T, label_sets, None)):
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
