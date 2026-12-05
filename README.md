# UPSTREAM

**See what's coming before it arrives.**

UPSTREAM is an AI-powered technology trend intelligence platform. This starter project gives you a runnable React dashboard and FastAPI backend, with a SQLite database and sample trend data.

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

## Environment
The first milestone runs without API keys. Copy `backend/.env.example` to `backend/.env` when you are ready to add integrations.

## Current status
- Landing page (`frontend/index.html`) introducing the project, pipeline and roadmap
- Dashboard UI with sample trend data
- FastAPI endpoints for health, trends, and source items
- SQLite persistence and automatic sample-data seeding
- Clear extension points for collectors and trend scoring

## Roadmap
1. Connect live sources: Hacker News, GitHub, arXiv and RSS.
2. Build robust topic extraction and deduplication.
3. Calculate momentum from observable activity over time.
4. Add AI-generated explanations with citations to collected evidence.
5. Add scheduled collection, tests and deployment.

## Important
Trend scores in the starter dataset are illustrative demo values, not live measurements. Do not present them as real-world trend rankings until the collection and scoring pipeline is implemented.
