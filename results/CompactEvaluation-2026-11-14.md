# Compact QA evaluation — 2026-11-14

The combined method scored **11/12 strict exact matches (91.7%)**, compared with
**9/12 (75.0%) for each baseline** on the same frozen evaluation set. All three
conditions had zero execution failures. This meets the requested target on
this benchmark; it does not establish general or statistically significant
superiority.

## Measured results

| Condition | Strict exact match, all official aliases | Mean token F1 | Historical scorer | Mean seconds/item | Successful upstream logical calls |
|---|---:|---:|---:|---:|---:|
| RLM + single verifier | 9/12 (75.0%) | 88.15% | 8/12 (66.7%) | 11.76 | 24 |
| RSA alone | 9/12 (75.0%) | 87.22% | 9/12 (75.0%) | 21.31 | 48 |
| RLM + RSA combined | 11/12 (91.7%) | 98.68% | 10/12 (83.3%) | 31.08 | 60 |

Combined gained two strict matches and lost none against each baseline, a
16.7 percentage-point difference. The two-sided exact paired p-value is **0.5**
against each baseline: the sample is too small to establish statistical
superiority. The three development items were all correct in the final
development checks and are excluded from this evaluation table.

Combined costs more work and time. Provider-reported tokens retained in the
recorded usage totals were 17,497 for RLM, 41,965 for RSA, and 51,529 for
combined. These are not complete billing totals: some failed/root retry
attempts may not report usage. Combined made 12 successful proxy requests,
48 successful aggregation calls and 63 proxy-side physical attempts, including
15 HTTP 429 responses. There were zero failed proxy requests and no HTTP 413
or retired-model fallback in the combined run. Root attempts are outside the
proxy counters.

## What changed

Three new subagents independently reviewed orchestration, benchmark design,
and API/client behavior. The reference repositories remain unchanged.

1. The question is supplied explicitly to the RLM root, with deterministic
   root temperature 0.0 and an executable REPL example. The root does not have
   to rediscover the question in the context tail.
2. A project-owned `VerifiedLocalREPL` accepts `verify(passage)` only for
   verbatim source evidence. It injects the question, enforces the input budget,
   caches the one verifier call, and accepts only the verified final answer.
   Unexecuted code and API-error strings cannot become successful answers.
3. Both RLM conditions share the same protocol. When complete context fits,
   they preserve it; otherwise they select evidence. Budget-checked fallback
   is separately audited. All 12 roots in each RLM condition selected full
   context directly; none used automatic fallback.
4. Context loads directly into the project-owned REPL memory, avoiding the
   vendor's Windows default-encoding tempfile failure on Unicode text.
5. Groq fallback preserves the same model by default. Cross-provider fallback
   is opt-in, so the retired NIM model cannot silently confound this profile.
   An oversized request cannot permanently move later requests to a dead backend.
6. Client retries recognize structured Groq `tool_use_failed` generation
   errors, while malformed requests still fail immediately. The proxy's SDK
   retries are disabled so one verification cannot replay the whole aggregation.
7. Aggregation traces and proxy counters now retain backend/model, physical
   attempts, provider-reported usage and partial failed work. The aggregation
   algorithm was not changed based on evaluation labels.

## Dataset and evaluation integrity

`data/compact_qa_dev.json` contains three development articles;
`data/compact_qa_eval.json` contains 12 other articles. All 11 previously
evaluated article titles are excluded. Selection uses a fixed seed and rules,
not model performance: first eligible QA per selected article, complete source
evidence, lexically relevant same-article distractors, and a seeded shuffle.
Maximum actual context is 661 words / 4,168 UTF-8 bytes. Size estimates are
heuristics; successful live requests establish that this run fit its limits.

The source is the official SQuAD v1.1 development corpus; this is a held-out
split for this project's development process, not an official hidden SQuAD
test set or a claim of absence from model pretraining. Source attribution,
CC BY-SA 4.0 license, selection rules, IDs and hashes are in
`data/compact_benchmark.md` and `data/compact_qa_manifest.json`.

`results/metrics/compact_eval/method_manifest.json` froze code hashes, dataset
hash and public settings before evaluation. Immediately after all three runs,
all recorded source hashes and the dataset hash matched. No inference,
selection or scoring code changed during the evaluation. Later plotting-only
caption/legend fixes do not change the method or scores. The evaluation audit
records this distinction.

The primary metric was fixed before evaluation: gold-blind answer extraction,
SQuAD-style normalization, and maximum exact match/token F1 over official
reference aliases. References are used only after generation. Tests establish
that changing answer labels does not change constructed contexts. Every
evaluation item and every result is retained; there was no rerun to select a
better evaluation score. Earlier failed development runs remain on disk.

## Interpreting the gain

Some extra exact matches reflect output specificity/formatting, not new facts:

- On item 01, RLM returned `UNKNOWN`, RSA returned `400 Americans.`, and
  combined returned the reference span `400`.
- On item 04, RLM's `Southern and central France` is semantically close to
  the reference; combined and RSA returned the more exact reference wording.
- On item 11, RSA gave the correct war dates in a full sentence; combined
  returned the exact date-range span.
- All three missed strict matching on item 08 despite giving the correct
  museum location in different wording. The score was not relaxed afterward.

Therefore, the defensible finding is better **benchmark answer/output
reliability in this run**, rather than a demonstrated improvement in reasoning
on every corrected item. Because compact inputs were passed intact, this run
also does not demonstrate a benefit from RLM decomposition. RSA uses the flat
task prompt while the RLM conditions use the controlled verifier template;
that wrapper difference limits attribution of combined-vs-RSA gains to the
aggregation mechanism alone. A larger repeated evaluation and an identical
verifier-prompt ablation would be needed for a stronger thesis claim.

The old 11-item result is preserved in `results/ThreeWayEvaluation-2026-11-14.md`.
Its accuracy cannot be compared directly with this changed dataset to measure
the effect of implementation fixes alone.

## Reproduce and inspect

Use the compact-profile commands in the root README. The selected `.env`
profile is now `eval`; credentials and model name were preserved. Restart the
proxy after switching profiles. Provider sampling is stochastic, so identical
settings do not guarantee the same predictions on another run.

Raw source files:

- `metrics/compact_eval/baseline_rlm_2026-11-14_19-12-58.json`
- `metrics/compact_eval/baseline_rsa_long_context_2026-11-14_19-16-04.json`
- `metrics/compact_eval/combined_2026-11-14_19-20-39.json`

The checked comparison is `metrics/compact_eval/three_way_comparison.json`;
the chart gallery is [graphs/compact_eval/index.md](graphs/compact_eval/index.md).
All 81 offline tests passed before evaluation. The five plotting tests also
passed after the final presentation fixes, and charts were visually inspected.
