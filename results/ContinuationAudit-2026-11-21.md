# Continuation audit: existing challenge and fair comparison

Inspected on 21 November 2026. This audit makes no new model requests and does
not alter existing task text, references, scorer, predictions or historical scores.

## Last session state

The manifest at
`results/metrics/challenge_smoke/challenge_2026-11-20_v1_smoke/run_manifest.json`
remains at `status=running`, with RSA as its active condition. The available
artifacts establish the following:

| Method | Saved questions | Typed exact matches | Recorded execution failures |
|---|---:|---:|---:|
| RLM | 5 of 5 | 5 of 5 | 0 |
| RSA | 1 of 5 | 1 of 1 saved | 0 among saved items |
| Combined | 0 of 5 | unavailable | unavailable |

The RLM legacy QA summary says 4/5 because deleting commas before normalizing
whitespace changes adjacent ordered identifiers. The prospectively declared
`task-specific-exact-v1` scorer correctly accepts its ordered answer and scores
all five saved predictions as correct. This is the existing declared primary
metric, not a new scoring change selected from these outputs.

The RSA console log shows a provider `RateLimitError` after its third successful
logical call on the first item. Its retry completed that item: the fourth
logical call finished after 32.9 seconds, and the checkpoint contains the
correct answer. The last update was 20 November at 22:13:54 local time. There is
no saved traceback, terminal error, completed second item or Combined startup.
These artifacts establish interruption/incompleteness; they do not establish
that rate limiting caused the ultimate interruption.

The existing runner deliberately rejects silently rerunning a partial condition.
It also requires an unchanged source fingerprint for resume. Preserve this
attempt and start a new named run after implementing the requested method work.
Do not relabel the old manifest as complete or compare its partial RSA score
against the completed RLM score.

## Analysis repairs

`experiments/analyze_challenge.py` now verifies that both RLM routes match the
declared iteration, depth and concurrent-subcall limits. Previously, matching
each other could pass even if both differed from the frozen profile.

When Combined declares an aggregation method version, RSA must declare the same
version. Earlier artifacts without that Combined field retain compatibility.
Malformed negative, nonfinite or Boolean resource measurements remain unknown
in exported resource fields. Physically impossible attempt totals below logical
call totals are rejected. Typed scoring and the existing twelve-test Holm family
are unchanged.

Validation: all 10 tests in `tests.test_challenge_analysis` passed, including
generation of four PNG artifacts and complete per-item exports.

## Next live comparison

First finish all source changes, then freeze a new run with Combined first,
followed by both existing baselines. Use the complete ten-item development split
for engineering validation. Do not choose another random seed because of its
ranking. A prospective order change belongs in the new manifest; it does not
rewrite the prior protocol or historical run.

```powershell
python -m experiments.run_multibench --split dev --dataset data/challenge_qa_dev.json --dataset-manifest data/challenge_qa_manifest.json --suite-name challenge --run-id challenge_improved_2026-11-21_dev --method-order combined baseline_rlm baseline_rsa_long_context
```

Inspect every execution and budget failure. Then use the frozen evaluation
split, unchanged references and all thirty questions. Source changes after
starting inference require their own explicit experiment rather than silently
mixing implementations.

```powershell
python -m experiments.run_multibench --split eval --dataset data/challenge_qa_eval.json --dataset-manifest data/challenge_qa_manifest.json --suite-name challenge --run-id challenge_improved_2026-11-21_eval --method-order combined baseline_rlm baseline_rsa_long_context
python -m experiments.analyze_challenge --dataset results/metrics/challenge_eval/challenge_improved_2026-11-21_eval/dataset.json --run-manifest results/metrics/challenge_eval/challenge_improved_2026-11-21_eval/run_manifest.json --output-dir results/graphs/challenge_eval/challenge_improved_2026-11-21_eval
```

These commands describe a new prospective comparison; this audit does not claim
they have already completed. Report all method outcomes, resource costs and
paired differences even if Combined ties or loses. Comparing this new cohort to
an earlier different dataset cannot by itself establish a method gain. A direct
before/after method claim needs a frozen previous-method control on the same
development items, with stochastic variation and unequal compute disclosed.
