# Backtest: does Upstream's Emerging rule catch real breakouts?

Sources: hn, arxiv, github · weeks 2023-05-01 to 2025-07-28 (118 weeks) · live rule: ≥5 mentions, ≥2 source types, ≥2× the week before.
Method and limitations: [METHODOLOGY.md](METHODOLOGY.md).

## Headline (live rule)

- **Caught 12 of 12 breakouts** (recall 100%) within ±4 weeks of launch; median lag 0.0 weeks.
- **26 false-positive flags**: precision 43% (flags near a real launch ÷ all flags).
- Established control terms were flagged in 0% of 1053 term-weeks.
- Missed: none.

## Breakouts

| Technology | Launch week | Caught? | Lag (weeks) | Flags near launch | Launch-week counts (HN / arXiv / GitHub) |
|---|---|---|---:|---:|---|
| 3D Gaussian Splatting | 2023-08-07 | yes | 2 | 2 | 2 / 1 / 1 |
| Mamba (selective state spaces) | 2023-11-27 | yes | 3 | 1 | 0 / 1 / 1 |
| OpenAI Sora | 2024-02-12 | yes | 0 | 1 | 27 / 0 / 15 |
| Google Gemma | 2024-02-19 | yes | -1 | 2 | 16 / 4 / 85 |
| Devin (Cognition) | 2024-03-11 | yes | 0 | 1 | 8 / 0 / 1 |
| Llama 3 | 2024-04-15 | yes | -3 | 3 | 56 / 1 / 96 |
| Kolmogorov-Arnold Networks | 2024-04-29 | yes | 0 | 1 | 11 / 1 / 29 |
| Model Context Protocol | 2024-11-25 | yes | 0 | 1 | 13 / 0 / 65 |
| DeepSeek-R1 | 2025-01-20 | yes | 0 | 2 | 42 / 4 / 123 |
| Vibe coding | 2025-01-27 | yes | 1 | 2 | 0 / 0 / 4 |
| Claude Code | 2025-02-24 | yes | -3 | 3 | 34 / 0 / 72 |
| Agent2Agent (A2A) protocol | 2025-04-07 | yes | 0 | 1 | 4 / 0 / 18 |

## Control terms (established before the window: any flag is a false positive)

| Term | Weeks flagged |
|---|---:|
| Kubernetes | 0 |
| PostgreSQL | 0 |
| React (UI library) | 0 |
| WebAssembly | 0 |
| Docker | 0 |
| Terraform | 0 |
| Apache Kafka | 0 |
| GraphQL | 1 |
| TensorFlow | 0 |

<details><summary>Every false-positive flag</summary>

- Google Gemma, week of 2023-05-29
- Google Gemma, week of 2023-08-14
- Google Gemma, week of 2023-10-23
- Google Gemma, week of 2023-11-13
- Google Gemma, week of 2024-01-15
- Llama 3, week of 2023-07-17
- Llama 3, week of 2023-09-25
- Llama 3, week of 2023-10-09
- Llama 3, week of 2024-01-29
- Llama 3, week of 2024-02-12
- Llama 3, week of 2024-03-11
- DeepSeek-R1, week of 2024-11-18
- DeepSeek-R1, week of 2024-12-02
- Vibe coding, week of 2024-03-04
- Claude Code, week of 2023-08-07
- Claude Code, week of 2023-11-27
- Claude Code, week of 2024-03-04
- Claude Code, week of 2024-04-01
- Claude Code, week of 2024-04-29
- Claude Code, week of 2024-06-03
- Claude Code, week of 2024-06-24
- Claude Code, week of 2024-07-15
- Claude Code, week of 2024-09-02
- Claude Code, week of 2024-09-16
- Claude Code, week of 2024-10-28
- GraphQL, week of 2025-06-23

</details>

## Sensitivity: other thresholds

| Min mentions | Growth | Min sources | Recall | Precision | Median lag | False positives |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 1.5× | 2 | 100% | 32% | 0.0 | 51 |
| 3 | 1.5× | 3 | 42% | 53% | 0 | 7 |
| 3 | 2× | 2 | 100% | 36% | 0.0 | 39 |
| 3 | 2× | 3 | 42% | 62% | 0 | 5 |
| 3 | 3× | 2 | 92% | 38% | 0 | 26 |
| 3 | 3× | 3 | 42% | 67% | 0 | 3 |
| 5 | 1.5× | 2 | 100% | 37% | 0.0 | 36 |
| 5 | 1.5× | 3 | 33% | 54% | 0.0 | 6 |
| 5 | 2× | 2 **(live)** | 100% | 43% | 0.0 | 26 |
| 5 | 2× | 3 | 33% | 64% | 0.0 | 4 |
| 5 | 3× | 2 | 92% | 52% | 0 | 13 |
| 5 | 3× | 3 | 33% | 71% | 0.0 | 2 |
| 10 | 1.5× | 2 | 83% | 57% | 0.0 | 13 |
| 10 | 1.5× | 3 | 33% | 86% | 0.0 | 1 |
| 10 | 2× | 2 | 83% | 67% | 0.0 | 8 |
| 10 | 2× | 3 | 33% | 86% | 0.0 | 1 |
| 10 | 3× | 2 | 75% | 80% | 0 | 3 |
| 10 | 3× | 3 | 33% | 100% | 0.0 | 0 |
| 25 | 1.5× | 2 | 67% | 64% | 0.0 | 5 |
| 25 | 1.5× | 3 | 33% | 100% | 0.0 | 0 |
| 25 | 2× | 2 | 67% | 90% | 0.0 | 1 |
| 25 | 2× | 3 | 33% | 100% | 0.0 | 0 |
| 25 | 3× | 2 | 67% | 100% | 0.0 | 0 |
| 25 | 3× | 3 | 33% | 100% | 0.0 | 0 |
