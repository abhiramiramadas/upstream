"""Semantic topic discovery: new topics found by meaning, not by keyword.

Items from the last week that no topic matched are embedded with a small local
model (BAAI/bge-small-en-v1.5 via fastembed; no API, no cost) and grouped:
the item with the most close neighbours seeds a group of everything within
SIMILARITY of it, those are removed, and so on. A group becomes a discovery
when it has MIN_GROUP items from two or more source types and has grown
against the week before (previous-week items that sit close to the group's
centre are counted as its history). It is labelled with its most distinctive
phrase. Groups that are the same story as a phrase discovery are skipped.

fastembed is optional (requirements-ml.txt); without it this step is skipped.
"""
from collections import Counter
from datetime import datetime, timedelta
import logging
import math
import os
from typing import Callable, Sequence
from sqlmodel import Session, select
from .discover import comparable_sources, display_form, headline, terms
from .models import Discovery, SourceItem, utcnow
from .scoring import WINDOW_DAYS
from .topics import match_topics

log = logging.getLogger("upstream.semantic")
MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
SIMILARITY = float(os.getenv("SEMANTIC_SIMILARITY", "0.82"))
MIN_GROUP = 6
MIN_GROWTH = 2.0
MIRROR = 0.93            # items this close across sources are the same work (a paper and its code repo)
MAX_RESULTS = 6
MAX_ITEMS = 8000

Embedder = Callable[[Sequence[str]], "object"]   # texts -> (n, d) array


def default_embedder() -> Embedder | None:
    try:
        from fastembed import TextEmbedding
        import numpy as np
    except ImportError:
        log.info("fastembed not installed; skipping semantic discovery (pip install -r requirements-ml.txt)")
        return None
    model = TextEmbedding(MODEL)
    return lambda texts: np.array(list(model.embed(list(texts), batch_size=256)), dtype="float32")


_cache: dict[str, object] = {}
_model_embedder: list = []   # created once per process


def embed_items(items: list[SourceItem], embed: Embedder | None = None):
    """Unit-length embeddings of item headlines, cached by text within this process.
    Returns None when no embedding model is available."""
    if embed is None:
        if not _model_embedder:
            _model_embedder.append(default_embedder())
        embed = _model_embedder[0]
        if embed is None:
            return None
        cache = _cache
    else:
        cache = {}
    import numpy as np  # present whenever an embedder exists

    texts = [headline(i) for i in items]
    missing = [t for t in dict.fromkeys(texts) if t not in cache]
    if missing:
        fresh = embed(missing)
        fresh = fresh / np.maximum(np.linalg.norm(fresh, axis=1, keepdims=True), 1e-9)
        cache.update(zip(missing, fresh))
    return np.stack([cache[t] for t in texts]).astype("float32")


def _stem(term: str) -> str:
    return " ".join(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in term.split())


def _label(group_texts: list[str], all_df: Counter, total: int) -> str | None:
    """A name for the group from its own words.

    One phrase if it dominates (in 30%+ of items); otherwise the two or three most
    distinctive words (common inside the group, rare outside it), since items grouped
    by meaning often share few words. Plurals are folded (flight/flights).
    """
    inside: Counter = Counter()
    for text in group_texts:
        inside.update({_stem(t) for t in terms(text)})
    global_df = Counter()
    for term, n in all_df.items():
        global_df[_stem(term)] += n
    scored = []
    for term, n in inside.items():
        share = n / len(group_texts)
        if share < 0.2 or n < 2:
            continue
        score = share * math.log((total + 1) / (global_df[term] + 1)) * (1.4 if " " in term else 1.0)
        scored.append((score, share, term))
    scored.sort(reverse=True)
    if not scored:
        return None
    if scored[0][1] >= 0.3:
        return scored[0][2]
    words = []
    for _, _, term in scored:
        if not any(term in w or w in term for w in words):
            words.append(term)
        if len(words) == 3:
            break
    return " · ".join(words)


def independent_sources(items: list[SourceItem], vectors) -> set[str]:
    """Sources that independently cover the group.

    A paper and its own GitHub repo say the same thing twice, so items that are
    near-identical across sources are merged and credited to whichever came first.
    """
    import numpy as np
    n = len(items)
    parent = list(range(n))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    sims = vectors @ vectors.T
    for a in range(n):
        for b in range(a + 1, n):
            if items[a].source != items[b].source and sims[a, b] >= MIRROR:
                parent[root(b)] = root(a)
    earliest: dict[int, SourceItem] = {}
    for k in range(n):
        r = root(k)
        if r not in earliest or items[k].published_at < earliest[r].published_at:
            earliest[r] = items[k]
    return {i.source for i in earliest.values()}


def semantic_discover(session: Session, now: datetime | None = None, embed: Embedder | None = None) -> list[Discovery]:
    now = now or utcnow()
    window = timedelta(days=WINDOW_DAYS)
    comparable = comparable_sources(session, now)
    rows = session.exec(select(SourceItem).where(SourceItem.published_at > now - 2 * window, SourceItem.published_at <= now,
                                                 SourceItem.is_demo == False)  # noqa: E712
                        .order_by(SourceItem.published_at.desc()).limit(MAX_ITEMS)).all()
    current = [i for i in rows if i.published_at > now - window and not i.topic]
    # both weeks are measured the same way: unmatched items, compared with the group's seed item
    previous = [i for i in rows if i.published_at <= now - window and i.source in comparable and not i.topic]
    if len(current) < MIN_GROUP:
        return []

    texts_cur = [headline(i) for i in current]
    vectors = embed_items(current + previous, embed)
    if vectors is None:
        return []
    import numpy as np  # only needed once the optional model has produced vectors

    cur, prev = vectors[:len(current)], vectors[len(current):]

    near = (cur @ cur.T) >= SIMILARITY
    alive = np.ones(len(current), dtype=bool)
    all_df = Counter(t for i in rows for t in terms(headline(i)))
    phrases = session.exec(select(Discovery)).all()
    phrase_sets = [set(map(int, d.item_ids.split(","))) for d in phrases if d.item_ids]
    phrase_terms = [w for d in phrases for w in [d.term.lower(), *d.related.lower().split(",")] if w]

    groups = []
    while True:
        counts = (near[:, alive].sum(axis=1)) * alive
        seed = int(counts.argmax())
        if counts[seed] < MIN_GROUP:
            break
        members = np.where(near[seed] & alive)[0]
        alive[members] = False
        items = [current[m] for m in members]
        sources = independent_sources(items, cur[members])
        centre = cur[members].mean(axis=0)
        centre /= max(np.linalg.norm(centre), 1e-9)
        before = int(((prev @ cur[seed]) >= SIMILARITY).sum()) if len(prev) else 0
        n = len(items)
        label = _label([texts_cur[m] for m in members], all_df, len(rows))
        log.info("semantic group: %d items vs %d before, %s, label=%r, e.g. %r",
                 n, before, "/".join(sorted(sources)), label, items[0].title[:80])
        if len(sources) < 2 or (n + 1) / (before + 1) < MIN_GROWTH:
            continue
        if label and match_topics(label.replace(" · ", " ")):
            continue   # it's an existing topic after all
        label = label or items[0].title[:60]
        ids = {i.id for i in items}
        if any(len(ids & s) / min(len(ids), len(s)) >= 0.5 for s in phrase_sets):
            continue   # same story as a phrase discovery
        words = set((label or "").replace(" · ", " ").lower().split())
        if any(words & set(t.split()) for t in phrase_terms):
            continue   # named the same as a phrase discovery
        order = sorted(range(n), key=lambda k: -float(cur[members[k]] @ centre))   # most typical first
        groups.append((n - before, label, [items[k] for k in order], before, sources))

    groups.sort(key=lambda g: -g[0])
    next_rank = len(phrase_sets) + 1
    found = []
    for k, (_, label, items, before, sources) in enumerate(groups[:MAX_RESULTS]):
        shown = " · ".join(display_form(part, items) for part in label.split(" · "))
        d = Discovery(term=shown, kind="meaning", mentions=len(items), previous_mentions=before,
                      source_count=len(sources), sources=",".join(sorted(sources)),
                      item_ids=",".join(str(i.id) for i in items[:6]), rank=next_rank + k)
        session.add(d)
        found.append(d)
    session.commit()
    return found
