# Prospective typed challenge analysis

Exploratory targeted synthetic challenge, not an official benchmark or a confirmatory study. One response per method/item; every item and failure remains in the denominator. Typed exact scoring was declared before inference and is applied identically to all methods. Wall time includes client pacing, provider waits and retries. Usage is recorded provider usage; missing measurements remain unknown. Proxy tokens are counted once. No price estimate or synthetic token F1 is reported.

Run: `challenge_improved_2026-11-21_dev_network`. Primary scorer: `task-specific-exact-v1`. 10 questions per method.

| Method | Typed exact matches | Mean seconds | Recorded tokens | Logical calls | Physical attempts | Failures |
|---|---:|---:|---:|---:|---:|---:|
| RLM | 10/10 (100.0%) | 10.48 | 18,348 | 20 | 31 | 0 |
| RSA | 10/10 (100.0%) | 36.93 | 51,202.00 | 40 | 47 | 0 |
| Combined | 10/10 (100.0%) | 36.86 | 58,169.00 | 50.00 | 59.00 | 0 |

## Family results

| Family | RLM | RSA | Combined |
|---|---:|---:|---:|
| Temporal updates | 2/2 | 2/2 | 2/2 |
| Multi hop | 2/2 | 2/2 | 2/2 |
| Conditional aggregation | 2/2 | 2/2 | 2/2 |
| Source precedence | 2/2 | 2/2 | 2/2 |
| Ordered constraints | 2/2 | 2/2 | 2/2 |

## Paired primary comparisons

Wins and losses refer to Combined. Family comparisons are descriptive. Holm adjustment covers all 12 predefined overall/family tests.

| Family | Baseline | Wins | Losses | Ties | Delta (points) | Exact p | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|
| overall | RLM | 0 | 0 | 10 | +0.00 | 1.0000 | 1.0000 |
| overall | RSA | 0 | 0 | 10 | +0.00 | 1.0000 | 1.0000 |
| temporal_updates | RLM | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| temporal_updates | RSA | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| multi_hop | RLM | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| multi_hop | RSA | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| conditional_aggregation | RLM | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| conditional_aggregation | RSA | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| source_precedence | RLM | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| source_precedence | RSA | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| ordered_constraints | RLM | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |
| ordered_constraints | RSA | 0 | 0 | 2 | +0.00 | 1.0000 | 1.0000 |

## Interpretation and provenance

A higher observed score does not establish general superiority. Nonsignificance does not establish equivalence. This targeted synthetic suite has no new natural-text holdout. Repeated stochastic responses, harder independent tasks and equal-budget controls remain needed. Typed extraction is gold-blind; references are used only for offline scoring. The historical QA metric and reports were not rewritten.

The source snapshot, result files, scoring policy, manifest and current analysis code hashes are retained in summary.json. The run manifest records frozen inference source hashes. Missing provider resources remain unknown. A successful full-context fallback is permitted; a recorded verification/fallback error cannot score as correct.

[Per-item data](per_item.csv) · [Method totals](method_summary.csv) · [Machine-readable analysis](summary.json)

![primary overall](primary_overall.png)

![family matrix](family_matrix.png)

![paired outcomes](paired_outcomes.png)

![resource tradeoff](resource_tradeoff.png)
