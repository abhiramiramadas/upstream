"""Backtest Upstream's Emerging Signals rule against technologies that really took off.

    python eval/backtest.py        # needs eval/data/{hn,arxiv,github}.csv from eval/fetch.py

For every term and every week in the window, the weekly counts from Hacker News, arXiv and
GitHub are turned into mentions and passed through Upstream's own `score_topics` (the same
function the live pipeline runs), with "now" at the end of that week. A term is flagged in a
week when `score_topics` marks it emerging.

Scoring:
  breakout detected  flagged at least once from 4 weeks before to 4 weeks after its launch date
  lag                weeks from the launch week to the first flag in that range (negative = early)
  missed trend       a breakout never flagged in that range
  false positive     a flag on a control term (already established) in any week, or a flag on a
                     breakout term more than 4 weeks before its launch (the name meant something else)
Writes eval/results.md and eval/results.json. Also re-runs the rule under other thresholds
to show the trade-off between catching more and flagging wrongly.
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
from app import scoring  # noqa: E402
from app.scoring import Mention, score_topics  # noqa: E402

TERMS = json.loads((HERE / "terms.json").read_text())
SOURCES = ["hn", "arxiv", "github"]
TOLERANCE = 4  # weeks either side of launch


def load():
    counts = defaultdict(lambda: defaultdict(dict))   # term -> week -> source -> n
    have = []
    for src in SOURCES:
        path = HERE / "data" / f"{src}.csv"
        if not path.exists():
            continue
        with path.open() as f:
            rows = list(csv.DictReader(f))
        if not rows:
            continue                                   # a source with no data isn't a source
        have.append(src)
        for r in rows:
            counts[r["term"]][date.fromisoformat(r["week"])][src] = int(r["count"])
    return counts, have


def mentions_for(week_counts: dict[str, int], week: date) -> list[Mention]:
    at = datetime(week.year, week.month, week.day) + timedelta(days=3, hours=12)
    return [Mention(at, src) for src, n in week_counts.items() for _ in range(n)]


def flags(counts, weeks, n_sources):
    """term -> set of weeks where score_topics calls it emerging."""
    out = defaultdict(set)
    for term, by_week in counts.items():
        for prev_w, w in zip(weeks, weeks[1:]):
            items = mentions_for(by_week.get(prev_w, {}), prev_w) + mentions_for(by_week.get(w, {}), w)
            if not items:
                continue
            now = datetime(w.year, w.month, w.day) + timedelta(days=7)
            s = score_topics({term: items}, now, n_sources)
            if term in s and s[term].is_emerging:
                out[term].add(w)
    return out


def week_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def evaluate(counts, weeks, n_sources):
    f = flags(counts, weeks, n_sources)
    rows, lags, missed, fp = [], [], [], []
    for b in TERMS["breakouts"]:
        launch = week_of(date.fromisoformat(b["date"]))
        near = sorted(w for w in f[b["slug"]] if abs((w - launch).days) <= TOLERANCE * 7)
        early_wrong = sorted(w for w in f[b["slug"]] if (launch - w).days > TOLERANCE * 7)
        lag = (near[0] - launch).days // 7 if near else None
        if lag is None:
            missed.append(b["name"])
        else:
            lags.append(lag)
        fp += [(b["name"], w) for w in early_wrong]
        rows.append({"name": b["name"], "launch": str(launch), "detected": lag is not None, "lag_weeks": lag,
                     "flags_near_launch": len(near), "flags_before_name_existed": len(early_wrong),
                     "counts_launch_week": {s: counts[b["slug"]].get(launch, {}).get(s, 0) for s in SOURCES}})
    control_rows = []
    for c in TERMS["controls"]:
        ws = sorted(f[c["slug"]])
        fp += [(c["name"], w) for w in ws]
        control_rows.append({"name": c["name"], "weeks_flagged": len(ws), "weeks": [str(w) for w in ws]})
    true_flags = sum(r["flags_near_launch"] for r in rows)
    return {
        "recall": len(lags) / len(TERMS["breakouts"]),
        "median_lag_weeks": statistics.median(lags) if lags else None,
        "missed": missed,
        "false_positive_flags": len(fp),
        "control_term_weeks": len(TERMS["controls"]) * (len(weeks) - 1),
        "control_flag_rate": sum(r["weeks_flagged"] for r in control_rows) / (len(TERMS["controls"]) * (len(weeks) - 1)),
        "precision": true_flags / (true_flags + len(fp)) if (true_flags + len(fp)) else None,
        "breakouts": rows, "controls": control_rows,
        "false_positives": [(n, str(w)) for n, w in fp],
    }


def with_rule(min_mentions, multiple, min_sources, fn):
    saved = (scoring.MIN_EMERGING, scoring.GROWTH_MULTIPLE, scoring.MIN_SOURCES)
    scoring.MIN_EMERGING, scoring.GROWTH_MULTIPLE, scoring.MIN_SOURCES = min_mentions, multiple, min_sources
    try:
        return fn()
    finally:
        scoring.MIN_EMERGING, scoring.GROWTH_MULTIPLE, scoring.MIN_SOURCES = saved


def pct(x):
    return "–" if x is None else f"{x:.0%}"


def main():
    counts, have = load()
    if not have:
        sys.exit("no data: run eval/fetch.py first")
    weeks = sorted({w for t in counts.values() for w in t})
    live = (scoring.MIN_EMERGING, scoring.GROWTH_MULTIPLE, scoring.MIN_SOURCES)
    main_result = evaluate(counts, weeks, len(have))

    grid = []
    for m in (3, 5, 10, 25):
        for g in (1.5, 2, 3):
            for s in sorted({2, min(3, len(have))}):
                r = with_rule(m, g, s, lambda: evaluate(counts, weeks, len(have)))
                grid.append({"min_mentions": m, "growth": g, "min_sources": s, "recall": r["recall"],
                             "precision": r["precision"], "median_lag_weeks": r["median_lag_weeks"],
                             "false_positive_flags": r["false_positive_flags"]})

    (HERE / "results.json").write_text(json.dumps(
        {"sources": have, "weeks": [str(weeks[0]), str(weeks[-1])], "live_rule": live,
         "result": main_result, "sensitivity": grid}, indent=1, default=str))

    r = main_result
    L = ["# Backtest: does Upstream's Emerging rule catch real breakouts?", "",
         f"Sources: {', '.join(have)} · weeks {weeks[0]} to {weeks[-1]} ({len(weeks)} weeks) · "
         f"live rule: ≥{live[0]} mentions, ≥{live[2]} source types, ≥{live[1]}× the week before.",
         "Method and limitations: [METHODOLOGY.md](METHODOLOGY.md).", "",
         "## Headline (live rule)", "",
         f"- **Caught {sum(b['detected'] for b in r['breakouts'])} of {len(r['breakouts'])} breakouts** "
         f"(recall {pct(r['recall'])}) within ±{TOLERANCE} weeks of launch; median lag "
         f"{r['median_lag_weeks']} weeks.",
         f"- **{r['false_positive_flags']} false-positive flags**: precision {pct(r['precision'])} "
         f"(flags near a real launch ÷ all flags).",
         f"- Established control terms were flagged in {pct(r['control_flag_rate'])} of "
         f"{r['control_term_weeks']} term-weeks.",
         f"- Missed: {', '.join(r['missed']) or 'none'}.", "",
         "## Breakouts", "",
         "| Technology | Launch week | Caught? | Lag (weeks) | Flags near launch | Launch-week counts (HN / arXiv / GitHub) |",
         "|---|---|---|---:|---:|---|"]
    for b in r["breakouts"]:
        c = b["counts_launch_week"]
        L.append(f"| {b['name']} | {b['launch']} | {'yes' if b['detected'] else '**missed**'} | "
                 f"{'' if b['lag_weeks'] is None else b['lag_weeks']} | {b['flags_near_launch']} | "
                 + " / ".join(str(c[s]) if s in have else "–" for s in SOURCES) + " |")
    L += ["", "## Control terms (established before the window: any flag is a false positive)", "",
          "| Term | Weeks flagged |", "|---|---:|"]
    for c in r["controls"]:
        L.append(f"| {c['name']} | {c['weeks_flagged']} |")
    if r["false_positives"]:
        L += ["", "<details><summary>Every false-positive flag</summary>", ""]
        L += [f"- {n}, week of {w}" for n, w in r["false_positives"]]
        L += ["", "</details>"]
    L += ["", "## Sensitivity: other thresholds", "",
          "| Min mentions | Growth | Min sources | Recall | Precision | Median lag | False positives |",
          "|---:|---:|---:|---:|---:|---:|---:|"]
    for g in grid:
        mark = " **(live)**" if (g["min_mentions"], g["growth"], g["min_sources"]) == live else ""
        L.append(f"| {g['min_mentions']} | {g['growth']}× | {g['min_sources']}{mark} | {pct(g['recall'])} | "
                 f"{pct(g['precision'])} | {g['median_lag_weeks']} | {g['false_positive_flags']} |")
    (HERE / "results.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
