# Detailed quality and resource analysis

One stochastic evaluation per method; all items and failures retained. Time is item wall time including client pacing, provider waits and retries. Direct-client telemetry, where available, retains failed-attempt usage independently of RLM success. Combined replaces proxy requests with upstream aggregation calls and counts proxy tokens once. Historical direct retry counts can be incomplete. Unknown measurements remain null. USD is a uniform uncached token-rate estimate, not an invoice or measured account charge; free-tier allowances, caching discounts and usage absent from provider error responses are not priced. Family, depth, length and difficulty comparisons are descriptive; this single run measures no between-run variance.

Run: `single_eval_2026-11-17`. 30 questions per method; one fresh evaluation, no repeated pass.

Pricing: input $0.15 and output $0.6 per million tokens. Source: https://console.groq.com/docs/model/openai/gpt-oss-120b.

| Method | Exact matches | Mean / p50 / p95 seconds | Total item seconds | Input / output tokens | Logical calls / physical attempts / retries | Estimated USD | USD / correct |
|---|---:|---:|---:|---:|---:|---:|---:|
| RLM | 29/30 (96.7%) | 6.88 / 9.03 / 12.30 | 206.28 | 31,687 / 2,970 | 60 / 79 / 19 | 0.006535 | 0.000225 |
| RSA | 27/30 (90.0%) | 33.72 / 31.95 / 39.46 | 1,011.58 | 61,161 / 6,698 | 120 / 124 / 4 | 0.013193 | 0.000489 |
| Combined | 28/30 (93.3%) | 33.37 / 32.01 / 32.24 | 1,001.08 | 81,652 / 7,963 | 150 / 153 / 3 | 0.017026 | 0.000608 |

## Benchmark comparisons

| Benchmark | Method | Exact matches | Mean seconds | Tokens/item | LLM attempts/item | Estimated USD/item | Failures |
|---|---|---:|---:|---:|---:|---:|---:|
| Single needle | RLM | 6/6 | 4.32 | 1,147.7 | 2.17 | 0.000203 | 0 |
| Multiple needles | RLM | 6/6 | 5.47 | 1,231.3 | 2.50 | 0.000237 | 0 |
| Variable tracking | RLM | 6/6 | 8.40 | 1,136.8 | 2.83 | 0.000219 | 0 |
| Aggregation | RLM | 6/6 | 8.21 | 1,163.8 | 2.83 | 0.000230 | 0 |
| Real-text QA | RLM | 5/6 | 7.98 | 1,096.5 | 2.83 | 0.000200 | 0 |
| Single needle | RSA | 6/6 | 38.65 | 2,235.7 | 4.50 | 0.000379 | 0 |
| Multiple needles | RSA | 6/6 | 34.08 | 2,479.2 | 4.17 | 0.000484 | 0 |
| Variable tracking | RSA | 6/6 | 31.95 | 2,221.5 | 4.00 | 0.000463 | 0 |
| Aggregation | RSA | 6/6 | 32.02 | 2,283.2 | 4.00 | 0.000483 | 0 |
| Real-text QA | RSA | 3/6 | 31.89 | 2,090.3 | 4.00 | 0.000390 | 0 |
| Single needle | Combined | 6/6 | 38.96 | 2,976.7 | 5.50 | 0.000516 | 0 |
| Multiple needles | Combined | 5/6 | 31.96 | 3,269.7 | 5.00 | 0.000643 | 0 |
| Variable tracking | Combined | 6/6 | 31.96 | 2,930.3 | 5.00 | 0.000580 | 0 |
| Aggregation | Combined | 6/6 | 31.96 | 2,979.5 | 5.00 | 0.000594 | 0 |
| Real-text QA | Combined | 5/6 | 32.00 | 2,779.7 | 5.00 | 0.000504 | 0 |

## Interpretation and provenance

Primary scores use the frozen strict QA exact-match rules. The separately disclosed ordered-list diagnostic does not replace those scores. Paired outcomes, exact p-values, Holm correction and configuration coverage are in [analysis.md](analysis.md). Token F1 is order-insensitive; it is not a test of list ordering.

Methods were executed sequentially in the recorded method order; provider conditions and unequal client pacing can affect latency. Item-time sums omit setup and between-item overhead. No between-run confidence intervals are available from one evaluation.

The inference source hashes were frozen before execution in the run manifest. This offline analyzer was added during that evaluation; its current code hash and the input file hashes are recorded in summary.json. Inference code was unchanged during execution.

[Graph gallery](index.md) · [Machine-readable report](summary.json) · [Per-item metrics](per_item.csv) · [Per-method metrics](method_resources.csv) · [Per-benchmark metrics](benchmark_resources.csv)
