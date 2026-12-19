# UPSTREAM

[![Tests](https://github.com/abhiramiramadas/upstream/actions/workflows/tests.yml/badge.svg)](https://github.com/abhiramiramadas/upstream/actions/workflows/tests.yml) [![Collect signals](https://github.com/abhiramiramadas/upstream/actions/workflows/collect.yml/badge.svg)](https://github.com/abhiramiramadas/upstream/actions/workflows/collect.yml) [![Live dashboard](https://img.shields.io/badge/live-dashboard-a78bfa)](https://abhiramiramadas.github.io/upstream/app/) [![Alerts feed](https://img.shields.io/badge/alerts-RSS-e6b66d)](https://abhiramiramadas.github.io/upstream/data/alerts.xml) [![Vercel](https://img.shields.io/badge/mirror-Vercel-black?logo=vercel)](https://upstream-six-wine.vercel.app/app/)

**Use it now, nothing to install:** **[open the live dashboard](https://abhiramiramadas.github.io/upstream/app/)** · [landing page](https://abhiramiramadas.github.io/upstream/) · [alerts feed (RSS)](https://abhiramiramadas.github.io/upstream/data/alerts.xml) · mirror on [Vercel](https://upstream-six-wine.vercel.app/app/). Data refreshes every 6 hours. The setup below is only for running your own copy.

**The story:** [I built a trend radar that has to show its evidence](https://abhiramiramadas.github.io/upstream/essay/), on what real data broke and how it was fixed.

[![UPSTREAM dashboard: trends, explanations with citations, compare, New on the radar and weekly reports](docs/media/tour.gif)](https://abhiramiramadas.github.io/upstream/app/)

**See what's coming before it arrives.**

UPSTREAM is an open-source technology trend intelligence platform. It collects posts, papers and repositories from Hacker News, RSS feeds, arXiv, GitHub and Hugging Face, matches them to topics, measures each topic's momentum week over week, and flags **Emerging Signals**: small topics that are accelerating across several independent sources, with the evidence behind every call.

## Stack
- Frontend: React, Vite, Recharts
- Backend: Python, FastAPI, SQLModel
- Database: SQLite

## Requirements
- Node.js 20+
- Python 3.10+

## Run your own copy (developers)

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then pull live data (or click **Collect now** in the dashboard):

```bash
python -m app.collect                  # every source
python -m app.collect hackernews rss   # just these
```

API: http://127.0.0.1:8000  
Interactive API docs: http://127.0.0.1:8000/docs

### 2. Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite:
- Landing page: http://localhost:5173/
- Dashboard: http://localhost:5173/app/

## Live site
- Landing page: https://abhiramiramadas.github.io/upstream/
- Dashboard: https://abhiramiramadas.github.io/upstream/app/ (mirror: https://upstream-six-wine.vercel.app/app/)

The dashboard on GitHub Pages shows **real data** with no server: `.github/workflows/collect.yml` runs every 6 hours, restores the rolling item archive (kept on the `upstream-data` branch as a single commit that is replaced each run, so it never grows the repo's history), collects, scores, explains, and commits `docs/data/snapshot.json`. When the API isn't reachable the dashboard reads that snapshot. Run it on demand from the repo's **Actions → Collect signals → Run workflow**.

For model-written explanations on the hosted site, add a `GEMINI_API_KEY` repository secret under Settings → Secrets and variables → Actions. A free key from Google AI Studio is enough: UPSTREAM uses Gemini 3.5 Flash-Lite, makes at most ~12 calls per run, spaces them 7 seconds apart, and stops for the run at the first quota or key error, keeping any explanation it already has. `ANTHROPIC_API_KEY` works too (Claude Haiku, paid).

GitHub Pages serves the `docs/` folder of `main` (Settings → Pages → Deploy from a branch → main → /docs): `docs/index.html` is the landing page, `docs/app/` the dashboard, `docs/data/` the data, and old `/docs/…` links redirect. After changing the frontend, rebuild and commit `docs/` (the snapshot is kept):

```bash
cd frontend
npm run build:pages
```

## How it works

```mermaid
flowchart LR
  subgraph Sources
    HN[Hacker News]
    RSS[RSS feeds]
    AX[arXiv]
    GH[GitHub]
    HF[Hugging Face]
  end
  Sources --> C[Collect<br/>normalise + dedupe]
  C --> DB[(SQLite<br/>21-day archive)]
  DB --> M[Match<br/>keywords + meaning]
  M --> S[Score<br/>momentum, growth, spread]
  S --> E[Emerging signals]
  S --> X[Explain<br/>cited evidence]
  DB --> D[New on the radar<br/>discover + semantic]
  S --> H[(History<br/>400 days)]
  E & X & D & H --> R[Weekly reports]
  E & X & D & H & R --> P[snapshot.json, CSV, RSS]
  P --> UI[Dashboard<br/>GitHub Pages + Vercel]
  DB -.-> API[FastAPI] -.-> UI
```

A GitHub Actions job runs this every 6 hours and commits the results to `docs/data/`, so the hosted dashboard needs no server. Locally, the FastAPI backend serves the same data live.

1. **Collect** — `backend/app/collectors/` has one module per source. Hacker News is queried a day at a time (its API returns at most 1,000 hits per query), arXiv is paged back across the whole window with the 3-second pause arXiv asks for, and GitHub is sampled equally from each week so older repos with more time to gather stars don't skew the comparison. Each returns normalised items; the pipeline stores them, deduplicating by external id and canonical URL (tracking parameters stripped). A failing source is recorded in `/api/runs` and never stops the others. The GitHub collector drops star-farmed spam repos (bot stars with zero forks, or "<paid app> for Windows 10/11" descriptions). Hugging Face adds two free feeds: Daily Papers (community-upvoted research, filed under its arXiv id so a paper the arXiv collector already has is merged, not counted twice, and gains its upvotes) and trending models created inside the window.
2. **Match** — `topics.py` maps each item to topics from a curated keyword list (word-boundary, case-aware for acronyms like RAG and MCP). A hit in the headline or tags counts; body text (abstracts, post text) needs two or more hits, so a paper that merely uses Qwen as a baseline isn't filed under open-weight models. GitHub language fields and language-only repo tags are ignored. Links are recomputed from stored text on every run, so editing `TOPICS` re-files history too. Items no phrase matched can still be filed **by meaning** (`meaning.py`): an item joins a topic when 6 of its 10 nearest keyword-matched neighbours in embedding space carry that topic and are close (similarity 0.80+). Every run checks the rule against keyword-labelled items with their labels hidden, and skips meaning matches if agreement is below 85%. Such items are tagged "matched by meaning" in the evidence. Neighbours come from exact search, or from a from-scratch HNSW index ([`hnsw.py`](backend/app/hnsw.py)) once the archive is large enough for it to pay off; [`benchmarks/`](benchmarks/README.md) measures both.
3. **Score** — `scoring.py` compares the last 7 days with the 7 before. Momentum (0–100) blends volume (45%), growth (35%) and spread across source types (20%), so a big but flat topic can't top the board on size alone. Volume is each source's *share* of items mentioning the topic, summed, so arXiv's ~600 papers a day don't outvote Hacker News. Growth on small counts is shrunk toward neutral (4 vs 1 is noise; 400 vs 100 isn't). Growth only compares time each source actually covers: a source with no history for the previous week is left out of growth (partial coverage is scaled to a full week), so a fresh database can't make everything look like it's exploding.
4. **Emerging Signals** — a topic is flagged when it has at least 5 mentions this week from 2+ source types and at least doubled (or is new). The reason is stored and shown.
5. **Explain** — `explain.py` writes 2–3 sentences on why each top trend is moving, citing numbered evidence drawn from each source in turn. With `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` set, a model writes it; citations that point at nothing are stripped, and a reply with no valid citation is rejected. Without a key, a plain evidence summary is shown, labelled as such. Explanations are cached until a trend's evidence changes.

Until the first successful collection the API serves illustrative sample data, clearly labelled; the first live collection replaces it.

6. **History** — `history.py` keeps daily mentions per topic for 400 days, past the 21-day item archive. Days are recorded only once every source has fully reported them (arXiv dates papers by submission and announces them a day or two later), so the newest days never look artificially quiet.
7. **New on the radar** — `discover.py` finds names and phrases rising fast across sources that no topic covers: at least tripled week on week, in two or more source types. Single words must be written like names (capitalised mid-sentence in Hacker News or GitHub titles, or acronyms), because arXiv capitalises every word; phrases that share items or word stems are grouped into one story. Promising ones are candidates to add to `TOPICS`.
7b. **Found by meaning** — `semantic.py` embeds the week's items that no topic matched with a small local model (BAAI/bge-small-en-v1.5 via fastembed: no API, no cost) and groups items that mean the same thing even when they share no words. Groups with 6+ items from 2+ source types that at least doubled on the week before are shown on the radar, labelled with their most distinctive words. Optional: `pip install -r requirements-ml.txt`; the scheduled workflow installs it.
8. **Weekly reports** — `report.py` writes one report per ISO week (leaders, risers and fallers with 10+ mentions, emerging signals, discoveries, the best item from each source, and a summary written by the model when a key is set). Reports are updated through the week and kept as JSON in `docs/data/reports/`.

The dashboard adds 30-day sparklines and a timeline per trend, a compare chart for up to three trends, a starred watchlist (kept in your browser), New on the radar, and the weekly reports.

## Does it work? (evaluation)

The Emerging rule is backtested against 12 technologies that clearly took off between 2023 and 2025 (MCP, DeepSeek-R1, Sora, Mamba, KAN, Claude Code and others, each with a sourced launch date) and 9 established control terms. Weekly counts from Hacker News, arXiv and GitHub are rebuilt from their public APIs ([`eval/fetch.py`](eval/fetch.py)) and run through the same `score_topics` the live pipeline uses ([`eval/backtest.py`](eval/backtest.py)). It reports how many breakouts were caught and how late, the missed ones, every false positive, and how other thresholds would trade recall for precision.

Results: [`eval/results.md`](eval/results.md) · method and limitations: [methodology page](https://abhiramiramadas.github.io/upstream/methodology/) ([source](eval/METHODOLOGY.md)) · wrong signal? [Report it](https://github.com/abhiramiramadas/upstream/issues/new?template=signal-feedback.yml).

## Open data
Everything the dashboard shows is published as static files, refreshed every 6 hours. Use them freely in a spreadsheet, notebook or your own app; no key, no rate limit beyond GitHub's.

| File | What's in it |
| --- | --- |
| [`data/trends.csv`](https://abhiramiramadas.github.io/upstream/data/trends.csv) | One row per trend: momentum, mentions this week and last, growth, source types, emerging flag and reason |
| [`data/history.csv`](https://abhiramiramadas.github.io/upstream/data/history.csv) | Mentions per trend per day (`day, trend, mentions`), up to 90 days |
| [`data/discoveries.csv`](https://abhiramiramadas.github.io/upstream/data/discoveries.csv) | New on the radar: phrase and meaning-based finds, with an example link |
| [`items.csv`](https://raw.githubusercontent.com/abhiramiramadas/upstream/upstream-data/items.csv) | Every item collected in the last 7 days: time, source, title, link, topic, how it was matched |
| [`data/snapshot.json`](https://abhiramiramadas.github.io/upstream/data/snapshot.json) | Everything the dashboard loads: the API's responses for trends, details with evidence and explanations, discoveries, history |
| [`data/reports/index.json`](https://abhiramiramadas.github.io/upstream/data/reports/index.json) | Weekly reports; each week at `data/reports/<year>-W<week>.json` |
| [`data/alerts.xml`](https://abhiramiramadas.github.io/upstream/data/alerts.xml) | RSS feed of new emerging signals, radar stories and weekly reports |

Quick start in Python: `pandas.read_csv("https://abhiramiramadas.github.io/upstream/data/history.csv")`. Item titles and links belong to their original sources and are shared as pointers to them.

## API
| Method | Path | What it returns |
| --- | --- | --- |
| GET | `/api/health` | Status and `data_mode` (`live` or `demo`) |
| GET | `/api/stats` | Counts for the dashboard header |
| GET | `/api/trends?category=&emerging=` | Topics with recent mentions, by momentum |
| GET | `/api/trends/{id}` | One topic with its explanation, citations and evidence |
| GET | `/api/signals` | Emerging Signals only |
| GET | `/api/sources?topic=&source=&limit=` | Latest collected items |
| GET | `/api/activity?days=7` | Items published per day |
| POST | `/api/collect?sources=` | Run a collection now |
| GET | `/api/runs` | Recent collection runs and their errors |
| GET | `/api/history?slugs=&days=30` | Daily mentions per trend |
| GET | `/api/discoveries` | New on the radar: rising phrases with example items |
| GET | `/api/reports` | Weekly reports, newest first |
| GET | `/api/reports/{week}` | One weekly report, e.g. `2026-W49` |

## Environment
Copy `backend/.env.example` to `backend/.env` to change sources, RSS feeds, arXiv categories, the lookback window, or to collect on a schedule (`COLLECT_INTERVAL_MINUTES`). No keys are required; `GITHUB_TOKEN` only raises GitHub's rate limit.

## Tests
```bash
cd backend
pip install -r requirements-dev.txt
pytest
```
The 54 tests use recorded-shape fixtures for every source, so they run offline. They cover collectors, deduplication, topic matching, momentum scoring, meaning matches, history, discovery, reports, explanations and the API, and run on every push to `backend/` ([Tests workflow](.github/workflows/tests.yml)).

## Roadmap
1. ~~Connect live sources: Hacker News, GitHub, arXiv and RSS.~~ Done
2. ~~Calculate momentum from observable activity over time.~~ Done, plus Emerging Signals
3. ~~AI-generated explanations with citations to collected evidence.~~ Done
4. ~~Topic discovery~~ Done: rising names and phrases, plus groups found by meaning with local embeddings (New on the radar)
5. ~~Historical timelines, trend comparison and weekly reports.~~ Done, plus a watchlist
6. ~~Live data on the hosted dashboard.~~ Done, via a scheduled snapshot
7. ~~Alerts~~ Done: since-your-last-visit changes in the dashboard, and an RSS feed (`docs/data/alerts.json` → `alerts.xml`)
8. ~~Topic matching by meaning~~ Done, with a self-check that switches it off if it disagrees with the keywords

## Limitations and trade-offs
- **It measures attention, not importance.** Scores count activity in the sources collected (Hacker News, the configured RSS feeds, arXiv, new GitHub repos, Hugging Face papers and models), not the whole internet. A topic that is huge on X, Reddit or in Chinese-language communities but quiet here will look small.
- **Topics are a hand-curated keyword list.** That is precise and explainable, but it misses new names until someone adds them. *New on the radar* and *Found by meaning* exist to surface those candidates; they don't add topics on their own.
- **Meaning matches are deliberately conservative.** An item needs 6 of its 10 nearest neighbours to agree at 0.80+ similarity, and the whole feature switches off for a run if it disagrees with the keywords more than 15% of the time. It files fewer items than it could, in exchange for rarely filing one wrong.
- **One week vs the week before is a short, noisy window.** Small topics swing a lot, which is why growth on small counts is shrunk toward neutral and emerging signals need several sources. The trade-off is that a genuinely new topic takes a few days to be flagged.
- **The hosted dashboard is a static snapshot.** It is up to 6 hours old, which keeps hosting free and the site fast, but there is no live API online. Running the backend locally gives live data.
- **SQLite and a 21-day item archive.** These are simple, free and fine for one collector; they wouldn't suit many writers or years of raw items. Daily counts are kept for 400 days in `history.py` instead.
- **Model-written explanations depend on a free API quota.** Uncited sentences are rejected, but a model can still summarise evidence badly. Without a key, a plain evidence summary is shown, labelled as such.
- **Nearest-neighbour search.** Exact search (one matrix multiply) is faster than the from-scratch HNSW index at today's size, because queries are batched and the index would be rebuilt every run, so HNSW only takes over past 200,000 labelled items. See [the benchmark](benchmarks/README.md).
- If the API and the snapshot are both unavailable, the dashboard falls back to clearly labelled sample data.

## What I learned

**A frontend and a backend are two programs that talk through an API.** This was my first project split into two halves: a React dashboard and a Python FastAPI server, joined by an API that returns JSON. FastAPI even writes interactive docs for its own endpoints at `/docs`. The other lesson is in the project's own essay: real data breaks assumptions, so a trend claim has to show its evidence.

More on [View Source](https://abhiramiramadas.github.io/view-source/projects/upstream.html), where I explain the tech behind my projects in plain words.
