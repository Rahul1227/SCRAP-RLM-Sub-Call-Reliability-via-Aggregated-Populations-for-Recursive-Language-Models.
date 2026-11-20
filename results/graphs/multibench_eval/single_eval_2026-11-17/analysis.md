# Compact multi-benchmark evaluation

One stochastic run per method on fixed compact adaptations. Every selected item, including failures, remains in each denominator. Descriptive Wilson intervals are not evidence of iid sampling; exact paired tests and Holm adjustment do not establish broad generalization. Length, depth and difficulty cells are descriptive and may be confounded.

30 matched evaluation items across 5 task families.

| Method | Exact match | Token F1 | Descriptive Wilson 95% | Failures | Mean seconds/item | Recorded tokens/item | Recorded calls/item |
|---|---:|---:|---|---:|---:|---:|---:|
| RLM | 29/30 (96.7%) | 98.9% | 83.3%–99.4% | 0 | 6.88 | 1155.2 | 2.63 |
| RSA | 27/30 (90.0%) | 93.3% | 74.4%–96.5% | 0 | 33.72 | 2262.0 | 4.13 |
| Combined | 28/30 (93.3%) | 95.6% | 78.7%–98.2% | 0 | 33.37 | 2987.2 | 5.10 |

## Paired comparisons

Wins mean Combined alone was correct; losses mean the baseline alone was correct. Ties include both-correct and both-incorrect items. Exact two-sided paired McNemar tests use only discordant pairs. Holm adjustment covers the entire predefined set of 12 overall and family tests.

| Family | Baseline | n | Wins | Losses | Ties | Accuracy delta | Exact p | Holm p |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| overall | RLM | 30 | 0 | 1 | 29 | -3.3% | 1.0000 | 1.0000 |
| overall | RSA | 30 | 2 | 1 | 27 | +3.3% | 1.0000 | 1.0000 |
| single_needle | RLM | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| single_needle | RSA | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| multi_needle | RLM | 6 | 0 | 1 | 5 | -16.7% | 1.0000 | 1.0000 |
| multi_needle | RSA | 6 | 0 | 1 | 5 | -16.7% | 1.0000 | 1.0000 |
| variable_tracking | RLM | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| variable_tracking | RSA | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| aggregation | RLM | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| aggregation | RSA | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| real_qa | RLM | 6 | 0 | 0 | 6 | +0.0% | 1.0000 | 1.0000 |
| real_qa | RSA | 6 | 2 | 0 | 4 | +33.3% | 0.5000 | 1.0000 |

## Interpretation

Combined has lower strict accuracy than RLM in this run (difference -3.3%; exact paired p=1.0000, Holm p=1.0000).

Combined has higher strict accuracy than RSA in this run (difference +3.3%; exact paired p=1.0000, Holm p=1.0000).

These are compact adaptations inspired by standard task families, not official full-length benchmark scores. The synthetic examples test controlled retrieval, tracking and aggregation; real-text QA adds natural language evidence. Inputs fit the verification budget, so success does not demonstrate long-context decomposition. The reasoning tasks match their hop structure or record count across the two length settings. Assigned depth can vary task difficulty, so depth comparisons remain descriptive and cannot isolate a causal placement effect.

Assigned depth is a construction setting, not a guarantee that every evidence fact occurs at that percentile. Distributed evidence may span a block or several positions. Some designs also vary hop count or the count/sum operation with assigned depth, so the depth plots cannot isolate a lost-in-the-middle effect. Measured actual_depth_fraction values, where available, are retained in per_item.csv. The CSV column uses source actual_depth_fraction when present, otherwise measured_depth_fraction; measured_depth_source_field identifies which definition supplied each measurement. An assigned target percentile is never substituted for a missing measurement.

Wilson intervals describe binomial sampling uncertainty under an iid assumption that is only approximate for this fixed, stratified corpus. One stochastic inference per item does not measure run-to-run variability. Independent replicas and repeated seeds are needed for stronger thesis claims.

Token totals are provider-reported usage retained by the runners, not tokenizer estimates. Combined proxy token totals are already included in RLM usage and are never added twice. Recorded upstream calls replace each proxy call with its recorded upstream attempts. Direct-client retries and usage from failed RLM trajectories may be absent; these are recorded costs, not a complete billing audit. Latency includes pacing, retries and provider time.

Verification protocol issues recorded by the shared comparator: 0. The complete issue list is preserved in summary.json.

## Task-family results

| Family | Method | n | Exact match | Token F1 | Failures |
|---|---|---:|---:|---:|---:|
| Single needle | RLM | 6 | 100.0% | 100.0% | 0 |
| Single needle | RSA | 6 | 100.0% | 100.0% | 0 |
| Single needle | Combined | 6 | 100.0% | 100.0% | 0 |
| Multiple needles | RLM | 6 | 100.0% | 100.0% | 0 |
| Multiple needles | RSA | 6 | 100.0% | 100.0% | 0 |
| Multiple needles | Combined | 6 | 83.3% | 83.3% | 0 |
| Variable tracking | RLM | 6 | 100.0% | 100.0% | 0 |
| Variable tracking | RSA | 6 | 100.0% | 100.0% | 0 |
| Variable tracking | Combined | 6 | 100.0% | 100.0% | 0 |
| Aggregation | RLM | 6 | 100.0% | 100.0% | 0 |
| Aggregation | RSA | 6 | 100.0% | 100.0% | 0 |
| Aggregation | Combined | 6 | 100.0% | 100.0% | 0 |
| Real-text QA | RLM | 6 | 83.3% | 94.4% | 0 |
| Real-text QA | RSA | 6 | 50.0% | 66.7% | 0 |
| Real-text QA | Combined | 6 | 83.3% | 94.4% | 0 |

## Post-hoc ordered-list diagnostic

Added after observing that SQuAD punctuation deletion joins comma-adjacent identifiers. This diagnostic is disclosed separately, has no new significance tests, and does not replace the frozen primary results. Token F1 is order-insensitive and cannot validate requested list order.

Exactly three V-six-digit identifiers, separated by ASCII commas with optional whitespace; case-insensitive and order-sensitive. Bare lists or entire standard answer wrappers only. Failures remain incorrect. Secondary task-aware accuracy replaces only multi-needle primary QA scores; all other primary scores are unchanged.

Diagnostic scoring version: `posthoc-ordered-three-v-identifiers-v1`. The implementation is identified by analysis_code_sha256. The frozen primary figures, paired tests and p-values above retain the original QA scorer.

| Method | Multi-needle n | Primary QA EM | Post-hoc ordered-list exact | Primary overall EM | Secondary task-aware overall EM |
|---|---:|---:|---:|---:|---:|
| RLM | 6 | 100.0% | 100.0% | 96.7% | 96.7% |
| RSA | 6 | 100.0% | 100.0% | 90.0% | 90.0% |
| Combined | 6 | 83.3% | 100.0% | 93.3% | 96.7% |

Per-item diagnostic results appear in ordered_list_correct in per_item.csv; non-list tasks are blank. Promoted and demoted item IDs are retained in summary.json. No new hypothesis tests are computed.

## Reproducibility

The source dataset hash, matched run settings, metrics-file hashes, current analysis-code hash, all observed grouping cells and rescores are retained in summary.json. When an explicit run manifest is supplied, its public metadata and frozen inference-source hashes are preserved separately from analysis_code_sha256, which identifies the code actually used for this analysis. per_item.csv contains the source dimensions and predictions. Missing per-item token measurements are blank, never filled with estimates.

## Figures

![01 overall accuracy](01_overall_accuracy.png)

![02 family method matrix](02_family_method_matrix.png)

![03 depth length method](03_depth_length_method.png)

![04 family length method](04_family_length_method.png)

![05 accuracy resource tradeoff](05_accuracy_resource_tradeoff.png)

![06 paired outcomes](06_paired_outcomes.png)

![07 item outcomes](07_item_outcomes.png)

![08 posthoc ordered list diagnostic](08_posthoc_ordered_list_diagnostic.png)

![09 complete dashboard](09_complete_dashboard.png)

![10 all metrics by benchmark](10_all_metrics_by_benchmark.png)

![11 latency distribution](11_latency_distribution.png)

![12 token and cost composition](12_token_and_cost_composition.png)

![13 llm invocations and retries](13_llm_invocations_and_retries.png)

![14 quality resource frontiers](14_quality_resource_frontiers.png)

![15 resources per correct answer](15_resources_per_correct_answer.png)

![16 benchmark time cost calls](16_benchmark_time_cost_calls.png)

![17 length depth resource profiles](17_length_depth_resource_profiles.png)

![18 per item resource audit](18_per_item_resource_audit.png)

![19 cumulative resource budget](19_cumulative_resource_budget.png)

![20 difficulty resource comparison](20_difficulty_resource_comparison.png)

