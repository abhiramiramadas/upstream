# How UPSTREAM ranks trends, and how well it works

**Methodology, evaluation and limitations**

UPSTREAM says a technology is gaining attention and shows the posts, papers and repos behind
that call. This page explains exactly how the call is made, tests it against technologies
that really did take off, and lists what it can't tell you.

## What it measures

Every 6 hours UPSTREAM collects items from Hacker News, a set of RSS feeds, arXiv, new GitHub
repos and Hugging Face. Each item is matched to topics from a hand-curated keyword list (and,
conservatively, by meaning; see the README). For each topic it then compares **the last 7 days**
with **the 7 days before**.

**Momentum (0–100)** is a weighted blend:

| Part | Weight | What it is |
|---|---:|---|
| Volume | 45% | The share of each source's items that mention the topic, summed so every source has equal say, relative to the busiest topic, square-rooted |
| Growth | 35% | This week vs last week, mapped to 0–1, then pulled toward neutral when counts are small: weight n / (n + 10), so 4 vs 1 counts for little and 400 vs 100 counts fully |
| Spread | 20% | How many independent source types mention it |

**Emerging Signal** is a separate yes/no call for things that are small but accelerating:

- at least **5** mentions this week,
- from at least **2** source types,
- and at least **2×** last week's count (or new this week).

Sources that don't cover all of last week (a new database, an API that can't reach back) are
scaled or left out of the growth comparison, so a fresh start doesn't make everything look
like it's exploding.

## The evaluation

Two weeks of live data can't show whether the rule works, so the evaluation rebuilds the past.
[`fetch.py`](fetch.py) asks three public APIs how many items mentioned each term in every week
from May 2023 to July 2025:

- **Hacker News**: stories matching the term (Algolia search API)
- **arXiv**: papers submitted that week matching the term
- **GitHub**: repositories created that week with the term in the name or description

[`backtest.py`](backtest.py) feeds those weekly counts, week by week, through UPSTREAM's own
`score_topics` function (the same code the live pipeline runs) and records every week the
rule says "emerging".

### Ground truth

**12 breakouts**, each with the date it was first announced and a source for that date
([`terms.json`](terms.json)): 3D Gaussian Splatting, Mamba, OpenAI Sora, Google Gemma,
Devin, Llama 3, Kolmogorov-Arnold Networks, Model Context Protocol, DeepSeek-R1, vibe coding,
Claude Code, and Google's Agent2Agent protocol.

**9 control terms** that were already established before the window (Kubernetes, PostgreSQL,
React, WebAssembly, Docker, Terraform, Kafka, GraphQL, TensorFlow). They have ups and downs, but
none of them "emerged" in 2023–2025, so any Emerging flag on them is a false positive.

### What counts as what

- **Caught**: the rule flags a breakout at least once from 4 weeks before to 4 weeks after its launch.
- **Lag**: weeks from the launch week to the first flag in that range (negative means early).
- **Missed trend**: a breakout never flagged in that range.
- **False positive**: any flag on a control term, or a flag on a breakout term more than 4 weeks
  before it existed (meaning the words matched something else).
- **Precision**: flags near a real launch, divided by all flags.

The backtest also re-runs the rule with other thresholds (minimum mentions, growth multiple,
minimum sources) to show the trade-off between catching more and flagging wrongly.

## Limitations

- **Three sources, not five.** RSS feeds and Hugging Face can't be queried for past weeks, so the
  backtest uses Hacker News, arXiv and GitHub only. Live UPSTREAM has more evidence to work with.
- **Search counts, not UPSTREAM's matcher.** Historical counts come from each API's own search,
  which is looser than UPSTREAM's word-boundary keyword matching. Ambiguous names (Mamba, Gemma,
  Devin) pick up unrelated items, which makes the baseline noisier than it would be live.
- **Weekly, not every 6 hours.** The backtest checks once per calendar week. The live system checks
  every 6 hours with a rolling window, so it can flag a few days sooner than the lag shown here.
- **The topic has to be on the list.** This tests the scoring rule assuming the topic is tracked.
  Live, a brand-new name is first surfaced by *New on the radar*, not by the Emerging rule.
- **Small, hand-picked ground truth.** 12 breakouts and 9 controls is enough to see how the rule
  behaves, not to put a precise number on it. Picking famous breakouts also favours the rule:
  these were all loud launches.
- **Attention is not importance.** A flag means more people are talking, publishing and building
  around something this week. It doesn't mean it is good, lasting or right for you.

## Tell me where it's wrong

If UPSTREAM flagged something that isn't real, or missed something that is, please
[open a signal report](https://github.com/abhiramiramadas/upstream/issues/new?template=signal-feedback.yml).
Every report is a test case for the next version of the rule.
