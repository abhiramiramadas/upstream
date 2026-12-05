# UPSTREAM

**See what's coming before it arrives.**

UPSTREAM is an open-source technology trend intelligence platform. It collects posts, papers and repositories from Hacker News, RSS feeds, arXiv and GitHub, matches them to topics, measures each topic's momentum week over week, and flags **Emerging Signals**: small topics that are accelerating across several independent sources, with the evidence behind every call.

## Stack
- Frontend: React, Vite, Recharts
- Backend: Python, FastAPI, SQLModel
- Database: SQLite

## Requirements
- Node.js 20+
- Python 3.10+

## Run locally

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
- Landing page: https://abhiramiramadas.github.io/upstream-starter/
- Dashboard: https://abhiramiramadas.github.io/upstream-starter/docs/app/

GitHub Pages serves `main` from the repo root, and the root `index.html` redirects to the built site in `docs/`. The hosted dashboard has no backend, so it runs in demo mode with the sample data.

After changing the frontend, rebuild the site and commit `docs/`:

```bash
cd frontend
npm run build:pages
```

## How it works
1. **Collect** — `backend/app/collectors/` has one module per source. Each returns normalised items; the pipeline stores them, deduplicating by external id and canonical URL (tracking parameters stripped). A failing source is recorded in `/api/runs` and never stops the others. The GitHub collector drops star-farmed spam repos (bot stars with zero forks, or "<paid app> for Windows 10/11" descriptions).
2. **Match** — `topics.py` maps each item to topics from a curated keyword list (word-boundary, case-aware for acronyms like RAG and MCP). Edit `TOPICS` to track new areas.
3. **Score** — `scoring.py` compares the last 7 days with the 7 before. Momentum (0–100) blends volume (45%, log-scaled), growth (35%) and spread across source types (20%), so a big but flat topic can't top the board on size alone.
4. **Emerging Signals** — a topic is flagged when it has at least 3 mentions this week from 2+ source types and at least doubled (or is new). The reason is stored and shown.

Until the first successful collection the API serves illustrative sample data, clearly labelled; the first live collection replaces it.

## API
| Method | Path | What it returns |
| --- | --- | --- |
| GET | `/api/health` | Status and `data_mode` (`live` or `demo`) |
| GET | `/api/stats` | Counts for the dashboard header |
| GET | `/api/trends?category=&emerging=` | Topics with recent mentions, by momentum |
| GET | `/api/trends/{id}` | One topic with its evidence items |
| GET | `/api/signals` | Emerging Signals only |
| GET | `/api/sources?topic=&source=&limit=` | Latest collected items |
| GET | `/api/activity?days=7` | Items published per day |
| POST | `/api/collect?sources=` | Run a collection now |
| GET | `/api/runs` | Recent collection runs and their errors |

## Environment
Copy `backend/.env.example` to `backend/.env` to change sources, RSS feeds, arXiv categories, the lookback window, or to collect on a schedule (`COLLECT_INTERVAL_MINUTES`). No keys are required; `GITHUB_TOKEN` only raises GitHub's rate limit.

## Tests
```bash
cd backend
pip install -r requirements-dev.txt
pytest
```
The tests use recorded-shape fixtures for every source, so they run offline.

## Roadmap
1. ~~Connect live sources: Hacker News, GitHub, arXiv and RSS.~~ Done
2. ~~Calculate momentum from observable activity over time.~~ Done, plus Emerging Signals
3. Add AI-generated explanations with citations to collected evidence.
4. Embedding-based topic discovery, to find topics that aren't on the keyword list.
5. Historical timelines, trend comparison and weekly reports.
6. Deployment of the API, so the hosted dashboard can show live data.

## Important
The hosted GitHub Pages dashboard has no backend, so it shows illustrative sample data. Scores are real only when the API has collected live data, and they measure attention in the sources collected, not the whole internet.
