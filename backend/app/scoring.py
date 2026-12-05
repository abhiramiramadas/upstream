"""Turn stored mentions into momentum scores and Emerging Signals.

For each topic we compare two equal windows ending at `now`:
  current  = mentions in the last WINDOW_DAYS
  previous = mentions in the WINDOW_DAYS before that

momentum (0-100) blends three things, so popularity alone can't win:
  45%  volume     log-scaled current mentions, relative to the busiest topic
  35%  growth     current vs previous window, mapped from -1..1 to 0..1
  20%  spread     how many independent source types mention it

A topic is an Emerging Signal when it is small but accelerating: at least
MIN_EMERGING mentions now, from at least two source types, and at least
double the previous window (or new this window).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import math

WINDOW_DAYS = 7
MIN_EMERGING = 3


@dataclass
class Mention:
    published_at: datetime
    source: str


@dataclass
class Score:
    mentions: int
    previous_mentions: int
    change_percent: float
    source_count: int
    momentum: int
    is_emerging: bool
    signal_reason: str


def score_topics(mentions: dict[str, list[Mention]], now: datetime, all_sources: int) -> dict[str, Score]:
    window = timedelta(days=WINDOW_DAYS)
    stats = {}
    for slug, items in mentions.items():
        current = [m for m in items if now - window < m.published_at <= now]
        previous = [m for m in items if now - 2 * window < m.published_at <= now - window]
        stats[slug] = (current, previous)

    busiest = max((len(c) for c, _ in stats.values()), default=0)
    out: dict[str, Score] = {}
    for slug, (current, previous) in stats.items():
        cur, prev = len(current), len(previous)
        if cur == 0 and prev == 0:
            continue
        sources = sorted({m.source for m in current})
        volume = math.log1p(cur) / math.log1p(busiest) if busiest else 0.0
        growth = ((cur - prev) / (cur + prev) + 1) / 2
        spread = len(sources) / max(all_sources, 1)
        momentum = round(100 * (0.45 * volume + 0.35 * growth + 0.20 * spread))
        change = round((cur - prev) / prev * 100, 1) if prev else (100.0 if cur else 0.0)
        emerging = cur >= MIN_EMERGING and len(sources) >= 2 and (prev == 0 or cur >= 2 * prev)
        reason = ""
        if emerging:
            was = "none" if prev == 0 else str(prev)
            reason = (f"{cur} mentions in the last {WINDOW_DAYS} days vs {was} in the {WINDOW_DAYS} before, "
                      f"across {', '.join(sources)}")
        out[slug] = Score(cur, prev, change, len(sources), max(0, min(100, momentum)), emerging, reason)
    return out
