# Reliability improvement validation

The previous working tree was committed as `eb0d0fa` before changes. Three
subagents separately implemented resource accounting, repeated-run orchestration,
and methodological review/task scoring; their work was reviewed and integrated.
Historical datasets, predictions, and primary reports were preserved.

## Verification

- `C:/Users/KIIT01/anaconda3/envs/thesis-rlm/python.exe -m unittest discover -s tests -v`:
  **177 tests passed in 31.383 seconds**. Full output: [reliability_tests.log](reliability_tests.log).
- Regression coverage includes serialization/flush/replace failures without
  checkpoint loss; failed gold-looking predictions; consensus-guard/profile
  mismatch; truncated responses and bounded retries with retained attempt usage;
  repeated-run permutations/interruption/source drift; missing resource data;
  explicit price calculation; proxy usage without double counting; and numeric,
  identifier and ordered-list scoring semantics.
- The six-repetition evaluation dry run passed, planned all six method orders,
  and reported a minimum of 1,980 upstream calls. Saved plan:
  [repeated_plan_validation.json](repeated_plan_validation.json). No inference
  requests were executed.
- Offline analysis of the exact saved `matched_v1` snapshot passed. Outputs:
  [report](efficiency/matched_v1_review/report.md),
  [JSON](efficiency/matched_v1_review/efficiency.json), and
  [PNG](efficiency/matched_v1_review/efficiency.png). The PNG was visually inspected.
- `git diff --check` passed.

Tests still emit upstream RLM unclosed-socket ResourceWarnings. Historical direct
retry/failed-trajectory accounting remains incomplete; latency includes unequal
client pacing. Trusted worker isolation, shared pacing, end-to-end deadlines,
complete attempt ledgers, new held-out difficulty strata, and equal-budget
conditions remain follow-up work. The task-specific scorer is implemented for
prospective development; it does not replace historical primary scoring or
silently change live runner scoring.

The new [defense protocol](../docs/defense_protocol.md) describes the proposed
confirmatory study separately from implemented features. The saved results do
not establish combined superiority over RLM: both score 29/30 under the disclosed
list-format diagnostic. No new accuracy results or dollar prices were invented.
