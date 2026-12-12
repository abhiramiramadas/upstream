"""Rebuild weekly mention counts for the backtest terms from one source's public API.

    python eval/fetch.py hn       # Hacker News stories (Algolia search API)
    python eval/fetch.py arxiv    # arXiv submissions (export API, 3 s between calls as arXiv asks)
    python eval/fetch.py github   # new GitHub repos created that week (search API; set GITHUB_TOKEN)

Writes eval/data/<source>.csv (term,week,count). Resumable: weeks already in the file are skipped,
so a run that hits a rate limit or a time limit can simply be started again.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TERMS = json.loads((HERE / "terms.json").read_text())
UA = {"User-Agent": "upstream-backtest (github.com/abhiramiramadas/upstream)"}


def weeks():
    start = date.fromisoformat(TERMS["window"]["start"])
    end = date.fromisoformat(TERMS["window"]["end"])
    start -= timedelta(days=start.weekday())          # Mondays
    d = start
    while d <= end:
        yield d
        d += timedelta(days=7)


def get(url, headers=None, tries=5):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={**UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 500, 502, 503) and attempt < tries - 1:
                wait = int(e.headers.get("Retry-After") or 0) or 30 * (attempt + 1)
                print(f"  {e.code}, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < tries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            raise


def ts(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def count_hn(q, wk):
    params = {"query": q, "tags": "story", "hitsPerPage": 0,
              "numericFilters": f"created_at_i>={ts(wk)},created_at_i<{ts(wk + timedelta(days=7))}"}
    data = json.loads(get("https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(params)))
    time.sleep(0.3)
    return data["nbHits"]


def count_arxiv(q, wk):
    end = wk + timedelta(days=6)
    terms = " ".join(t if t in ("AND", "OR") else f"all:{t}" for t in re.findall(r'"[^"]+"|\S+', q))
    query = f"({terms}) AND submittedDate:[{wk:%Y%m%d}0000 TO {end:%Y%m%d}2359]"
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": query, "start": 0, "max_results": 1})
    text = get(url)
    time.sleep(3.1)                                   # arXiv API terms: one request every 3 seconds
    m = re.search(r"<opensearch:totalResults[^>]*>(\d+)<", text)
    return int(m.group(1)) if m else 0


def count_github(q, wk):
    end = wk + timedelta(days=6)
    params = {"q": f"{q} in:name,description created:{wk}..{end}", "per_page": 1}
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    data = json.loads(get("https://api.github.com/search/repositories?" + urllib.parse.urlencode(params), headers))
    time.sleep(2.2)                                   # search API: 30 requests a minute with a token
    return data["total_count"]


COUNTERS = {"hn": count_hn, "arxiv": count_arxiv, "github": count_github}


def main(source: str, budget_minutes: float = 330):
    out = HERE / "data" / f"{source}.csv"
    out.parent.mkdir(exist_ok=True)
    done = set()
    if out.exists():
        with out.open() as f:
            done = {(r["term"], r["week"]) for r in csv.DictReader(f)}
    new = not out.exists()
    started = time.time()
    with out.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["term", "week", "count"])
        for term in TERMS["breakouts"] + TERMS["controls"]:
            q = term["q"][source]
            for wk in weeks():
                if (term["slug"], str(wk)) in done:
                    continue
                if time.time() - started > budget_minutes * 60:
                    print("time budget reached; run again to continue", flush=True)
                    return
                n = COUNTERS[source](q, wk)
                w.writerow([term["slug"], wk, n])
                f.flush()
            print(f"{source} {term['slug']} done", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 330)
