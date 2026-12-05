# I built a trend radar that has to show its evidence

**6 Dec 2026 · @abhirami ramadas**

Every week someone tells me a technology is "taking off". I wanted a tool that could say whether that was true, and show me the posts, papers and repos that prove it.

So I built [UPSTREAM](https://abhiramiramadas.github.io/upstream/app/). It reads Hacker News, a handful of tech feeds, arXiv and new GitHub repos every six hours. It works out which topics are gaining attention, flags the small ones that are accelerating, and explains each move in a few sentences with numbered citations. It's free, open source, and runs without a server.

The interesting part isn't the dashboard. It's how often the real data tried to make it lie, and what it took to stop that.

## One rule: show the evidence

UPSTREAM has one rule. No claim appears without the items behind it, one click away.

The pipeline is simple to describe:

1. **Collect** about 9,600 items over three weeks from four sources, deduplicated by URL.
2. **Match** each item to topics like AI Agents, Rust or Quantum Computing, first by keyword and then by meaning.
3. **Score** each topic by comparing this week with last week: how many mentions, how fast they grew, and how many independent sources carry it.
4. **Flag** a topic as an *emerging signal* only when it is small, at least doubling, and seen in two or more kinds of source.
5. **Explain** the top trends with a language model that may only cite the evidence it is shown.

Each step sounded obviously correct when I wrote it. Then I pointed it at the real internet.

## What real data broke

The first live run said 12 of 18 topics were emerging. Almost everything was "exploding". None of it was true.

The cause was boring. Hacker News's search API returns at most 1,000 results per query, and arXiv's returned 300. So my "last two weeks" was really five days of Hacker News and one day of arXiv. Last week looked empty, and anything compared with empty looks like growth. The fix was to fetch one day at a time, and to only compare weeks a source actually covers. After that, the same data showed growth between -29% and +64%, and nothing emerging. Which is what a normal week looks like.

Then the other traps, one by one:

- **Bought stars.** About half of GitHub's "new repos with the most stars" were spam: "<paid app> for Windows 10/11", each with about 330 stars and zero forks. Bots star, but they don't fork. Filtering on that removed all 136 spam repos in the sample.
- **Passing mentions.** A paper that uses Qwen as a baseline isn't about open-weight models. Counting every word in abstracts filed 223 papers under the wrong topic. Now body text needs two mentions; a title needs one.
- **The newest days always look quiet.** arXiv dates a paper by submission but publishes it a day or two later. Daily charts showed every topic crashing at the right edge. History now stops at the last day every source has fully reported.
- **Language tags aren't news.** Every TypeScript repo was counting as news about JavaScript runtimes.

## When the model lies politely

The explanations come from a free language model. On its first run it wrote that the Model Context Protocol was "seeing a surge in developer adoption". That week, mentions were down 22%.

It wasn't malicious. I had given it the evidence but not the numbers, so it filled the gap with the most plausible story. Now the prompt includes the real week-over-week change, and the model is told not to describe momentum the figure doesn't support. The next run said MCP "decreased by 21.9% week-over-week".

It also cited sources in ways nothing could check: grouped as `[1, 3, 7]`, attached to numbers no source said, and once as `[UPSTREAM topic data]`, which doesn't exist. Every reply is now cleaned. Groups are split, invented brackets are dropped, and a reply that cites nothing real is thrown away in favour of a plain summary.

The lesson I keep relearning: a fluent sentence is not evidence. The system has to be built so a fluent sentence can't stand alone.

## Finding topics nobody listed

A keyword list only finds what you already knew to look for. The point of a radar is the thing you didn't.

The first attempt counted words that jumped week over week. It surfaced "daily", "reader" and "account". Real stories are usually *names*, so a single word now has to be written like one: capitalised mid-sentence on Hacker News or GitHub, or an acronym like NSA. arXiv capitalises Every Word In A Title, so its titles don't get a vote. On 18 real words that rule kept every real story and dropped every generic one.

The second layer works by meaning. A small embedding model, which runs free inside the scheduled job, groups items that say the same thing in different words. Two traps showed up straight away:

- **An unfair comparison.** This week was measured one way and last week another, so every group looked like it was shrinking (24 items "vs 141 before"). Both weeks now use the same test.
- **A paper and its own code repo** counted as two independent sources. That was the only reason an "Odometry" group passed. Near-identical items across sources now count once.

The same model also files items under existing topics when they use different words. Before it touches the numbers, each run checks itself: it hides the labels on 800 items the keywords already classified and sees whether it agrees. Below 85% agreement, it switches itself off for that run. On the first real run it agreed 91% of the time and filed 561 items the keywords had missed.

## What it found, and what it costs

The first week it ran properly, the radar's top find was a story that wasn't on any list: **post-quantum cryptography**. It had 36 items, against 3 the week before, across Hacker News, tech news feeds and arXiv. The items included an NSA advisory urging an immediate move to quantum-safe encryption, a joint statement from OpenAI and Anthropic, and papers on how to migrate. Nothing in my topic list mentioned it. The radar found it anyway, because the phrase jumped across independent sources at once.

The meaning layer found one more: **tabular foundation models**. A TabPFN-4 launch on Hacker News landed alongside independent papers, and none of them used my keywords.

The running cost is ₹0 a month. Collection runs on GitHub Actions, the site is GitHub Pages, the embedding model runs locally inside the job, and the explanations use Gemini's free tier, which UPSTREAM stays well inside. If the free quota ever runs out, it stops asking and keeps the last good explanation.

## What I'd tell myself at the start

- **Distrust your first exciting result.** "12 topics exploding" was a bug. A normal week looks boring, and that's how you know the measurement works.
- **Make every number explain itself.** If a chart or a sentence can't point at its evidence, it shouldn't be on the page.
- **Give automation an off switch it can flip itself.** The meaning layer checks its own accuracy each run and steps aside when it's unsure.

UPSTREAM is open source. You can use the [live dashboard](https://abhiramiramadas.github.io/upstream/app/) with nothing to install, subscribe to the [alerts feed](https://abhiramiramadas.github.io/upstream/data/alerts.xml) in any RSS reader, or read the [code on GitHub](https://github.com/abhiramiramadas/upstream). Each week it also writes a short report on what led, what moved and what's new. If you find something it got wrong, I'd love to hear about it. That's how most of this got built.
