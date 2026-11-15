# Recorded efficiency review

This is a descriptive reanalysis of the selected matched run. It does not establish superiority, causal efficiency gains, or generalization. The original primary scoring and all failed items are retained.

| Method | Correct | Mean s | p50 s | p95 s | Tokens | Upstream attempts | Tokens/correct | Attempts/correct | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| RLM | 28/30 | 5.94 | 9.19 | 10.06 | 34,697 | 60 | 1,239.18 | 2.14 | unknown |
| RSA | 26/30 | 32.03 | 32.00 | 32.42 | 68,180 | 121 | 2,622.31 | 4.65 | unknown |
| Combined | 29/30 | 34.67 | 33.59 | 43.21 | 90,016 | 153 | 3,104.00 | 5.28 | unknown |

Recorded usage only; historical direct RLM retries and failed trajectory usage may be absent. Recorded upstream attempts include direct successful client calls plus aggregation attempts; they are lower bounds when direct retry telemetry is absent. Proxy tokens are never counted twice. Latency sums item wall times, including pacing and retries; it is not total experiment wall time. Estimated USD applies supplied uniform rates to retained token usage, not a provider invoice. Unknown and incomplete totals are null, not zero.

Quantiles use linear interpolation at (n-1)*q.

Historical consensus_guard_min_votes is incomplete; missing values are unknown.

## Post-hoc ordered-list diagnostic

The primary scoring above is unchanged. A disclosed post-hoc diagnostic tolerates comma spacing for ordered identifier lists. It can remove a formatting-driven accuracy difference. Incremental resources per additional correct answer above use the primary score only.

- RLM: 29/30 under the diagnostic.
- RSA: 27/30 under the diagnostic.
- Combined: 29/30 under the diagnostic.

## Combined compared with each baseline

Incremental resources divide the difference in total recorded work by additional correct answers. They are undefined when combined gains no correct answers. These are observed tradeoffs, not statistical tests.

| Baseline | Additional correct | Extra item seconds | Extra tokens | Extra attempts | Seconds/additional correct |
|---|---:|---:|---:|---:|---:|
| RLM | 1 | 861.84 | 55,319 | 93 | 861.84 |
| RSA | 3 | 79.05 | 21,836 | 32 | 26.35 |

## Pricing and interpretation

USD is unknown because input/output rates were not supplied. Unknown cost does not mean free inference.

Pareto membership is reported separately for each resource in efficiency.json. It uses observed accuracy and recorded resources only, without significance claims. An unknown resource prevents a complete frontier for that resource.

![Latency and resources per correct answer](efficiency.png)

Input and implementation SHA-256 hashes in efficiency.json identify the exact source files used. No API requests are made by this analysis.
