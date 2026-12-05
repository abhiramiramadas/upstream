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

Coverage: a source only counts toward growth for the part of the previous window
it actually covers (from its earliest stored item). Partial coverage is scaled up
to a full window; a source with under MIN_COVERAGE of the previous window is left
out of growth entirely. Without this, a fresh database (or a source whose API caps
how far back it reaches) makes last week look empty and everything look like it's
exploding.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import math

WINDOW_DAYS = 7
MIN_EMERGING = 3
MIN_COVERAGE = timedelta(days=2)


@dataclass
class Mention:
    published_at: datetime
    source: str


@dataclass
class Score:
    mentions: int
    previous_mentions: int      # previous window, scaled for coverage, comparable sources only
    change_percent: float
    source_count: int
    momentum: int
    is_emerging: bool
    signal_reason: str
    compared_mentions: int = 0  # current-window mentions from sources that also cover the previous window


def _prev_scale(coverage: dict[str, datetime] | None, now: datetime, window: timedelta) -> dict[str, float] | None:
    """Per source: multiplier for previous-window counts, or 0 when it can't be compared."""
    if coverage is None:
        return None
    prev_start, prev_end = now - 2 * window, now - window
    scale = {}
    for source, earliest in coverage.items():
        covered = prev_end - max(earliest, prev_start)
        scale[source] = window / covered if covered >= MIN_COVERAGE else 0.0
    return scale


def score_topics(mentions: dict[str, list[Mention]], now: datetime, all_sources: int,
                 coverage: dict[str, datetime] | None = None) -> dict[str, Score]:
    """`coverage` maps each source to the earliest time it has data for (None = assume full)."""
    window = timedelta(days=WINDOW_DAYS)
    scale = _prev_scale(coverage, now, window)
    stats = {}
    for slug, items in mentions.items():
        current = [m for m in items if now - window < m.published_at <= now]
        previous = [m for m in items if now - 2 * window < m.published_at <= now - window]
        stats[slug] = (current, previous)

    busiest = max((len(c) for c, _ in stats.values()), default=0)
    out: dict[str, Score] = {}
    for slug, (current, previous) in stats.items():
        cur = len(current)
        if scale is None:
            comparable_cur, prev = cur, len(previous)
        else:
            comparable_cur = sum(1 for m in current if scale.get(m.source, 0) > 0)
            prev = round(sum(scale.get(m.source, 0) for m in previous))
        if cur == 0 and not previous:
            continue
        comparable = scale is None or any(v > 0 for v in scale.values())
        sources = sorted({m.source for m in current})
        volume = math.log1p(cur) / math.log1p(busiest) if busiest else 0.0
        growth = ((comparable_cur - prev) / (comparable_cur + prev) + 1) / 2 if comparable and (comparable_cur + prev) else 0.5
        spread = len(sources) / max(all_sources, 1)
        momentum = round(100 * (0.45 * volume + 0.35 * growth + 0.20 * spread))
        if not comparable:
            change = 0.0
        else:
            change = round((comparable_cur - prev) / prev * 100, 1) if prev else (100.0 if comparable_cur else 0.0)
        emerging = (comparable and comparable_cur >= MIN_EMERGING and len(sources) >= 2
                    and (prev == 0 or comparable_cur >= 2 * prev))
        reason = ""
        if emerging:
            was = "none" if prev == 0 else str(prev)
            reason = (f"{comparable_cur} mentions in the last {WINDOW_DAYS} days vs {was} in the {WINDOW_DAYS} before, "
                      f"across {', '.join(sources)}")
        out[slug] = Score(cur, prev, change, len(sources), max(0, min(100, momentum)), emerging, reason,
                          comparable_cur)
    return out
