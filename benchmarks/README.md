# Benchmarks

## HNSW vs exact nearest-neighbour search

Upstream's *matched by meaning* step finds, for every unmatched item, its 10 nearest
keyword-matched items in embedding space. [`backend/app/hnsw.py`](../backend/app/hnsw.py)
is a from-scratch implementation of HNSW (Malkov & Yashunin, 2018) in numpy: layered
graphs, greedy descent, beam search with `ef`, and the neighbour-diversity heuristic.
[`hnsw_bench.py`](hnsw_bench.py) compares it with exact search. Raw numbers: [`hnsw.md`](hnsw.md), [`hnsw.json`](hnsw.json).

### What the numbers say

- **Accuracy is not the problem.** Recall@10 is 0.97–0.98 at `ef=16` on 10–30k items and
  0.998+ from `ef=32` up. The decision that matters (does an item join a topic: 6 of 10
  neighbours agree at similarity ≥ 0.80) was identical to exact search in 100% of queries
  at every setting tested.
- **For one query at a time, HNSW wins and the gap grows with size.** At 30,000 items a
  single query takes ~1.1 ms with HNSW (`ef=64`) against ~22 ms exact: about **20× faster**,
  and exact cost grows linearly with the archive while HNSW's barely moves.
- **For Upstream's actual workload, exact still wins today.** Upstream classifies all
  unmatched items in one batch, and a batched matrix multiply costs only ~0.75 ms per query
  at 30,000 items. HNSW also has to be built every run: ~140 s for 30,000 items in pure Python.
- **So Upstream uses exact search until the labelled archive passes 200,000 items**
  (`UPSTREAM_HNSW_MIN_ITEMS`), where build time is repaid. The self-check in `meaning.py`
  runs on whichever search is in use, so a bad index switches the feature off rather than
  filing items wrongly.

### Limitations of this benchmark

- The vectors are synthetic stand-ins for sentence embeddings, not Upstream's real ones
  (the embedding model isn't downloadable in the environment the benchmark was run in).
  Real embeddings can be harder for graph search, so recall at low `ef` may be lower.
- Pure Python is slow to build: libraries such as hnswlib or FAISS do the same algorithm
  in C++, typically one to two orders of magnitude faster. The point here is understanding
  and measuring the algorithm, not beating them.
- Timings come from one small cloud machine (2 vCPUs) and vary run to run.

Reproduce:

```bash
cd backend
pip install -r requirements-dev.txt
python ../benchmarks/hnsw_bench.py 2000 10000 30000
```
