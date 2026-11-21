# Compact evaluation: expanded offline resource report

**No new model calls.** This report reuses the original 14 November 2026 compact evaluation: 12 fixed questions and the same saved predictions, aliases and primary scorer. It adds measurements and figures; it is not a new inference run or a result for today's updated aggregator.

| Method | Exact match | F1 | Mean seconds | Logical LLM calls | Recorded tokens | Estimated USD | USD / correct |
|---|---:|---:|---:|---:|---:|---:|---:|
| RLM | 9/12 (75.0%) | 88.15% | 11.76 | 24 | 17,497 | $0.003066 | $0.000341 |
| RSA | 9/12 (75.0%) | 87.22% | 21.31 | 48 | 41,965 | $0.007070 | $0.000786 |
| Combined | 11/12 (91.7%) | 98.68% | 31.08 | 60 | 51,529 | $0.008957 | $0.000814 |

Combined gained two exact matches and lost none against each baseline. The two-sided paired exact p-value is 0.5 against each. This small saved run supports the observed difference, not general or statistically significant superiority.

## Accounting and missing telemetry

Successful logical calls are **24 RLM, 48 RSA and 60 Combined**. Combined's 12 proxy requests expand to 48 upstream aggregation calls; they are not added as a further 12 calls. Its proxy tokens are already present in the saved client usage and are included exactly once.

| Method | Successful logical calls | Measured aggregation attempts | Measured aggregation retries | Minimum observed total attempts | Complete physical attempt total |
|---|---:|---:|---:|---:|---|
| RLM | 24 | unknown | unknown | 24 | unknown |
| RSA | 48 | 52 | 4 | 52 | 52 |
| Combined | 60 | 63 | 15 | 75 | unknown |

RLM/direct-root retries and token usage from some unsuccessful attempts were not retained. Unknown values are blank in CSV and null in JSON, never invented or treated as zero. RSA per-item tokens are available; RLM and Combined complete per-item token totals are not. Combined per-item proxy token deltas are exported separately. Item-level logical root calls are recovered only after matching each saved root trajectory to its question. No item token allocation is guessed from method averages.

Queue versus inference time, cache-hit tokens, and actual billed charges were not recorded. Wall time includes pacing and retries.

## Estimated cost

The explicit historical uniform-rate scenario is **$0.15 per million input tokens** and **$0.6 per million output tokens**, reused from the saved 17 November report. Formula: `(recorded input tokens × input rate + recorded output tokens × output rate) / 1,000,000`. These estimates are not current provider prices or invoices. Missing failed-attempt usage, caching and free-tier treatment are not reconstructed.

## Recorded experiment parameters

`recorded_parameters.csv` and `summary.json` retain all public settings found in the historical run files: model/provider, reasoning effort, completion/input limits, temperatures, population, rounds, seed, consensus guard, RLM depth/iterations/concurrency, evidence policy and configured fallback labels. The original RLM iteration limit was **4**. Newer settings are not backfilled into historical runs. Missing maximum-request-token bounds, direct-inference schema and other later additions remain unrecorded.

## Saved five-family benchmark results

The added multibench figure uses actual completed runs, with no projected accuracy. On 15 November Combined scored 29/30, RLM 28/30 and RSA 26/30. On 17 November Combined scored 28/30, RLM 29/30 and RSA 27/30 on the same questions. Combined leads both baselines in the first run, while the later run changes that ranking. These records do not establish a consistent or statistically clear Combined advantage. Both complete runs are shown to retain that distinction.

[Recorded family scores](multibench_family_results.csv)

## Files and reproduction

- [Method totals](method_summary.csv)
- [All 36 saved method/item outcomes and available measurements](per_item.csv)
- [Historical settings](recorded_parameters.csv)
- [Machine-readable report and source hashes](summary.json)
- [Integrity checks](validation.json)
- [Open visual gallery](index.html)

Rebuild locally without model requests:

```powershell
python "final graphs/build_report.py"
```

All source inputs are hashed before and after analysis. The original dataset, metrics, manifest, predictions, primary scores and existing graphs are unchanged. The report script is stored alongside the exports.

## Figures

### Compact QA: answer quality and computational cost
12 evaluation questions per method

Recorded 14 November 2026 results. Cost scenario: USD 0.15 per million input tokens; USD 0.60 per million output tokens.

![Compact QA: answer quality and computational cost
12 evaluation questions per method](01_quality_and_resources.png)

### Input and output token usage

Proxy tokens are included once. Missing failed-attempt usage is not estimated.

![Input and output token usage](02_token_composition.png)

### Count upstream model work, including the aggregation proxy

Combined: 12 root + 48 aggregation calls = 60. Its 12 proxy requests are not added again.

![Count upstream model work, including the aggregation proxy](03_llm_call_breakdown.png)

### Physical attempts: measured portions and honest coverage

RLM/direct root retries were not retained. Unknown complete totals are not reported as zero.

![Physical attempts: measured portions and honest coverage](04_attempts_and_retries.png)

### Latency distribution across the same twelve questions

Wall time includes pacing, retries and provider waits. Quantiles interpolate at (n-1)q.

![Latency distribution across the same twelve questions](05_latency_distribution.png)

### Estimated cost from recorded tokens

Historical scenario: input $0.15/M and output $0.6/M. No invoice or current-price claim.

![Estimated cost from recorded tokens](06_estimated_cost.png)

### Resource efficiency, retaining every question

Totals divide by 9 RLM, 9 RSA or 11 Combined correct answers; unsuccessful answers still consume resources.

![Resource efficiency, retaining every question](07_resources_per_correct.png)

### Combined gained two answers and lost none in this saved run

Two-sided paired exact p=0.5 against each baseline. Twelve questions do not establish general superiority.

![Combined gained two answers and lost none in this saved run](08_paired_outcomes.png)

### Every original answer outcome

Original references, predictions, aliases, primary scoring and denominator are unchanged.

![Every original answer outcome](09_item_correctness.png)

### Per-question latency on identical tasks

Connecting lines follow item order; they do not represent time trends or independent repetitions.

![Per-question latency on identical tasks](10_item_latency.png)

### The observed accuracy gain used additional resources

Descriptive tradeoffs for this saved run. Extra work and higher accuracy do not establish a causal benefit.

![The observed accuracy gain used additional resources](11_quality_resource_tradeoff.png)

### Five-family benchmark: strict exact-match accuracy
Two recorded evaluations on the same 30 questions

Six questions per family. The two panels reuse the same frozen items; they are not independent datasets or a pooled sample.

![Five-family benchmark: strict exact-match accuracy
Two recorded evaluations on the same 30 questions](13_recorded_multibench_accuracy.png)
