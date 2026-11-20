# Single evaluation validation — 2026-11-17

Run ID: `single_eval_2026-11-17`.

Exactly one fresh evaluation was completed on the frozen 30-question evaluation
split: six questions in each of five families, evaluated once by each of RLM,
RSA and Combined. No development preflight, repeated pass or failed-item
resampling was executed. Provider/client retries remain part of that evaluation.

The manifest records execution from 07:05:21 to 07:42:35 UTC. All 90 method/item
records are present; every method completed with zero execution failures.

| Method | Strict exact matches | Logical upstream calls | Physical upstream attempts | Recorded retries | Provider-reported tokens | Estimated uncached USD |
|---|---:|---:|---:|---:|---:|---:|
| RLM | 29/30 | 60 | 79 | 19 | 34,657 | 0.00653505 |
| RSA | 27/30 | 120 | 124 | 4 | 67,859 | 0.01319295 |
| Combined | 28/30 | 150 | 153 | 3 | 89,615 | 0.01702560 |

The separately disclosed ordered-list format diagnostic changes Combined to
29/30. It changes no RLM or RSA outcomes and does not replace the primary score.
Both overall paired comparisons have two-sided exact p=1.0 and Holm-adjusted
p=1.0. This single evaluation does not establish general superiority.

Validation completed:

- `python -m unittest discover -s tests -q`: **184 tests passed**. Evidence:
  [full test log](detailed_full_validation.log).
- New tests cover threaded counters, failed direct completions, retries,
  cumulative proxy deltas, missing measurements, cost calculations, zero-correct
  denominators, resource conservation, provenance and PNG/table export.
- Exactly 20 detailed PNG figures and 90 per-item CSV records were exported.
- Benchmark totals reconcile with method totals for elapsed time, tokens,
  logical calls, physical attempts, retries and estimated USD.
- A contact sheet of all 20 figures and full-size dashboard/difficulty charts
  were visually inspected. Two legends were moved outside the data areas and
  figures regenerated offline. No inference was repeated for layout fixes.
- Frozen inference source hashes still match the execution manifest. The
  pre-existing analysis module changed only to display missing token totals as
  unavailable; the new offline analyzer records its own current code hashes.
- `git diff --check` passed. Existing upstream submodule changes were preserved.

Cost is a uniform uncached token-rate estimate using $0.15 input and $0.60 output
per million tokens, verified against [Groq's model page](https://console.groq.com/docs/model/openai/gpt-oss-120b)
on 2026-11-17. It is not an invoice: free-tier allowances, cache discounts and
usage absent from provider error responses are not included. Item wall times
include client pacing, provider waits and retries; unequal pacing prevents a pure
inference-speed claim.

[Detailed report](graphs/multibench_eval/single_eval_2026-11-17/detailed_analysis.md)
· [Graph gallery](graphs/multibench_eval/single_eval_2026-11-17/index.md)
· [Execution manifest](metrics/multibench_eval/single_eval_2026-11-17/run_manifest.json)
