# Progress

## Compact protocol rebuild and fresh evaluation

Three new subagents rebuilt evidence verification, client budgeting/accounting,
and a compact SQuAD benchmark. On the frozen 12-item evaluation, combined
scored 11/12 strict matches (91.7%); RLM and RSA each scored 9/12 (75.0%).
All methods had zero execution failures; combined completed all 12 proxy
requests. All 81 offline tests passed. The paired p-value is 0.5 against each
baseline, so this is not a general/statistically significant superiority claim.
Several gains are answer-format improvements, and the compact runs preserved
full context rather than demonstrating a decomposition benefit. See
[the complete report](results/CompactEvaluation-2026-11-14.md) and
[new graphs](results/graphs/compact_eval/index.md). Old runs are preserved.

## Evaluation graphs

`python -m experiments.plot_results` now renders the matched comparison and
timestamp-scoped proxy logs into eight PNG/SVG chart pairs in `results/graphs/`.
See [the gallery](results/graphs/index.md). Five plotting tests passed, and
all generated charts were visually checked against the 11-item results.

## Matched README evaluation — 2026-11-14

Completed fresh runs of all three methods on the same 11 items using the
README commands. Existing-score accuracy: RLM 4/11, RSA 5/11, combined 3/11.
Strict exact match: RLM 2/11, RSA 5/11, combined 3/11. These results do not
support combined superiority. The configured NIM fallback is retired (HTTP
410), and RLM evidence/delegation compliance remains unreliable. See
[the evaluation report](results/ThreeWayEvaluation-2026-11-14.md) and
[the machine-readable comparison](results/metrics/three_way_comparison.json).

## Latest reliability review — 2026-11-14

See [ReliabilityReview.md](ReliabilityReview.md) for the current fallback,
aggregation method, test results and live validation. The sections below are
historical progress notes. All three Groq accounts passed live checks; 40
regression tests passed. Aggregation quality improved at the implementation
level, but superiority over the baselines still needs matched measurement.

## Project Summary

This thesis project tests whether Recursive Language Model (RLM) sub-calls become more reliable when each sub-call is routed through an RSA-style population aggregation layer.

The required architecture from `PLAN.md` is:

```text
RLM root call -> active provider directly
RLM depth-1 sub-call -> local proxy server -> RSA-style aggregator -> active provider -> aggregated answer
```

The project must not modify `rlm/` or `RSA/`. Those folders are cloned reference libraries. All project code belongs in `src/`, `experiments/`, `data/`, and `results/`.

## Current Environment

- Working directory: `C:\Users\KIIT01\Desktop\Thesis`
- Python: dedicated `thesis-rlm` conda env, Python 3.11
- Model provider: **Groq** (`openai/gpt-oss-120b`), not NVIDIA NIM

### Provider switch: NIM → Groq — RESOLVED

NIM's free tier hit `429 Too Many Requests` on every Phase B verification attempt. Switched to Groq, which is OpenAI-compatible (`https://api.groq.com/openai/v1`), so no new dependency was needed. `groq/compound` was ruled out (agentic system, ~10x token overhead, stricter daily cap). Settled on `openai/gpt-oss-120b`. `src/config.py` has a `MODEL_PROVIDER` switch (`"groq"`/`"nim"`) computing `ACTIVE_*` values that `NIMClient` uses by default.

**Multi-key fallback chain — configured.** `config.py` reads `GROQ_API_KEY`, `GROQ_API_KEY2`, and `GROQ_API_KEY3` into the ordered `FALLBACK_CHAIN`, and `NIMClient` fails over across those backends on retryable errors before trying the other provider. Use only keys and accounts permitted by the provider's current terms and limits.

**Unresolved security issue:** the original NIM key was pasted into a chat conversation and into `PLAN.md` (now scrubbed from `PLAN.md`). `.env` still has the same key. **Rotation has not been confirmed.**

## Global Implementation Rules

- Keep all tunables in `src/config.py` or `.env`. Never hardcode secrets/models/hyperparameters in logic files.
- Type hints on function signatures. Short, single-purpose functions.
- Do not silently swallow API failures — but a crash on example N of a multi-example run should not destroy the results already paid for on examples 1..N-1 (see per-example fault isolation, below).
- Before any run expected to cost more than ~10 API calls, print the estimate and require explicit confirmation past that threshold.

## Files Present On Disk (by phase)

### Phase A - Model Client With Throttling — Verified

- `src/config.py`, `src/nim_client.py` (throttling, retry, provider switch), `.env.example`, `requirements.txt`.
- `nim_client.py` fixes made along the way: `_is_rate_limit_error` now treats HTTP 413 ("request too large") as non-retryable and distinct from a real 429 — Groq mislabels 413s with the same `rate_limit_exceeded` error code, and retrying an oversized request is never going to succeed no matter how long you wait. `MODEL_MAX_COMPLETION_TOKENS` lowered from an initial 8192 to 2000 after discovering Groq's free tier caps `openai/gpt-oss-120b` at **8,000 tokens per minute per org, prompt + requested completion counted together against a single request** — 8192 alone already exceeded that before any prompt content was even counted. `EmptyResponseError` added and treated as retryable: GPT-OSS reasoning models can spend their whole completion budget on hidden reasoning and return empty `message.content` on hard problems (a known upstream GPT-OSS/Groq quirk, confirmed via a public GitHub issue), especially likely at low `reasoning_effort`.

### Phase B - Aggregator — Verified

`experiments/verify_aggregator.py` ran a connection check, small aggregation (N=2,K=2,T=1), and the full spec (N=4,K=2,T=2) cleanly against Groq. `src/aggregator.py`'s `RSAAggregator` now also accepts an optional `on_call_complete` callback (progress reporting), backward-compatible.

### Phase C - Proxy Server — Verified

`experiments/verify_proxy_server.py` confirmed the running proxy correctly aggregates a real request end to end (12 upstream Groq calls, correct answer). Fixed a bug where the response's `model` field fell back to `config.NIM_MODEL_NAME` instead of `config.ACTIVE_MODEL_NAME`.

### Phase D/E - Wire into RLM / Baselines — Run, with real findings (see below)

- `experiments/run_combined.py` hosts shared helpers used by the other three scripts: `load_long_context_examples`/`load_flat_examples` (now spread evenly across the benchmark file by index instead of taking a plain prefix — see S-NIAH findings below for why), `build_prompt`/`build_prompt_flat`, `build_run_output`, `merge_usages`, `write_metrics` (now accepts an optional fixed `timestamp` so incremental per-example saves overwrite one file instead of spawning dozens), `confirm_or_exit_rlm_run`/`confirm_or_exit_aggregator_run`.
- `run_baseline_rlm.py` and `run_combined.py` both now have **per-example fault isolation**: each example's RLM call is wrapped in `try/except`; a failure records `[ERROR: no answer produced]` for that one example and the run continues, with results saved to disk after every example rather than only at the end. This was necessary in practice — see the tool-call bug below.
- `run_baseline_rsa.py` and `run_ablation.py` have the same per-example isolation, added earlier, plus a live `ProgressCounter` (`src/progress.py`, shared) since these runs can take minutes with no other feedback.
- **A real, recurring bug discovered in practice**: GPT-OSS-120B on Groq occasionally emits a native tool call (e.g. `repo_browser.open_file`) even though the request declares no tools, which Groq's API rejects with `400 Tool choice is none, but model called a tool`. This originates inside `rlm/clients/openai.py`, which is the read-only reference library — cannot be fixed at the root without violating the no-modification rule. The per-example fault isolation above is the correct scope-appropriate mitigation: contain the damage rather than patch code we're not allowed to touch.

### Phase F - Scoring — Verified against real output, with fixes

- `src/scoring.py`'s `extract_labeled_answer` was rewritten: it now prefers the **last** labeled match, not the first, and strips markdown formatting (`**`, backticks) before accepting a candidate. Root cause: models often print a bold header like `**Final answer:**` followed by the real value on the next line (or after a self-correction); the old first-match regex was grabbing the empty/markdown-only header. Confirmed on a real run: two AIME answers that were actually correct (`70`, `16`) had been scored wrong before this fix, because the extractor pulled `"**"` and `"** 16"` instead of the real values. `experiments/rescore_metrics.py` was added to re-score an existing `results/metrics/*.json` file with corrected logic **without spending any more API calls** — confirmed the fix on the affected run (accuracy went from 0.33 to 1.00, i.e. that run was actually 3/3, not 1/3).
- `normalize_answer` was also updated to match the official SQuAD evaluation (lowercase, drop articles, strip punctuation except mid-number decimal points, collapse whitespace) once the long-context benchmark switched to real SQuAD-style text answers (see below) — needed so e.g. "the Denver Broncos" still matches "Denver Broncos".

### Phase G - Metrics — Partial

`run_baseline_rsa.py` has a real, correctly-scored run (3 AIME examples, 3/3 correct after the scoring fix). `run_baseline_rlm.py` has a real run on the redesigned S-NIAH set (see finding below). `run_combined.py` and `run_ablation.py` have not been run yet at meaningful scale. No full-benchmark run (all 30 AIME, all 11 S-NIAH) has happened yet.

### Phase H - Ablation — Code written, unrun at scale

### Phase I - Writeup — Not started

## Benchmark Datasets

- **`data/aime_2025_subset.json`** — real AIME 2025 (30 problems). Used by `run_baseline_rsa.py`, `run_ablation.py`.
- **S-NIAH — redesigned, see finding below.** `data/s_niah_subset.json` (synthetic templated needle, `src/niah_generator.py`) is now superseded and kept only for reference. The active file is `data/s_niah_real_subset.json`, generated by `src/real_niah_generator.py`, which embeds 11 real SQuAD v1.1 dev-set question-answer pairs (Rajpurkar et al. 2016, CC BY-SA 4.0) in the same procedurally-generated filler padding, across the same short/medium/long tiers. Shared filler logic was extracted into `src/filler_text.py` to avoid duplicating it between the two generators.

## Major Finding: S-NIAH Cannot Force Real RLM Recursion At This Scale

This took two rounds to fully diagnose and is worth recording precisely, since it affects whether the `run_combined` condition can produce meaningful results at all.

**Round 1 — synthetic needle was regex-solvable.** The original templated needle ("the secret access code for X is N") let RLM solve it with a single zero-cost `re.findall()` inside its own REPL sandbox — no tokens, no sub-calls, at any haystack size, since Python regex doesn't care about scale. RULER's (Hsieh et al., COLM 2024) own fix for this is embedding real SQuAD/HotpotQA pairs instead of synthetic templates, so that's what was built (`real_niah_generator.py`).

**Round 2 — real text still didn't force recursion.** A real run on the redesigned dataset (7 examples, spread across tiers) produced genuinely realistic failures — a near-miss (answered "photosynthesis" instead of the more specific "the Calvin cycle") and a full hallucination (asked to find "Middle Rhine Valley," which is stated directly in the passage, the model instead fabricated an entire unrelated essay about a Schiller poem from its own pretrained knowledge) — but checking the raw iteration log directly (`results/logs/baseline_rlm_*.jsonl`) confirmed `rlm_calls: []` (empty) throughout. Still zero real sub-calls.

**Root cause, confirmed via the log, not assumed:** it isn't about content type at all. RLM's REPL truncates any single `print()` to ~20K characters, but the harness allows `max_iterations=6` turns. 2-3 turns of slicing comfortably covers the current "long" tier (~8,000 words, well under 20K characters even at that tier). The model never runs out of room to read the haystack directly within its turn budget, so it never needs to delegate — regardless of whether the needle is a synthetic template or real prose.

**Decision (see chat this came from for full reasoning): do not scale S-NIAH haystacks further.** Forcing real recursion would need haystacks large enough to exceed what fits across the turn budget — likely tens of thousands of words — with uncertain payoff (unknown exactly how large is "large enough," each attempt costs real quota to find out) and real downside (the `run_combined` condition multiplies every sub-call by a full aggregation cycle, so a few huge examples could burn the whole daily quota for only 1-2 data points). Documenting "RLM does not recurse on contexts at or below ~8,000 words given a 6-turn budget, independent of whether the needle is synthetic or real" as a legitimate, citable finding instead, and redirecting remaining effort to the AIME/RSA side, which is fully working and closer to the thesis's core claim (RSA-style aggregation improving reliability) than proving RLM recursion specifically.

## Current Blockers, In Priority Order

1. **`run_combined` and `run_ablation` have not been run at meaningful scale.** `run_baseline_rsa` and `run_baseline_rlm` have real (small-scale) results; the other two conditions still need real runs.
2. **No full-benchmark run** (all 30 AIME, all 11 S-NIAH) has happened under any condition — only small smoke-test subsets so far.
3. **NIM key rotation still unconfirmed.**

## Next Step

Given the S-NIAH recursion finding above, prioritize the AIME/RSA side:
1. Run `run_baseline_rsa.py` on the full 30-example AIME set (raise `MAX_EXAMPLES_PER_RUN`; cost = `30 × 12 = 360` calls).
2. Run `run_ablation.py` on the same set.
3. Run `run_combined.py` and `run_baseline_rlm.py` on the full 11-example S-NIAH set as a secondary/supplementary result, with the recursion-limitation finding stated plainly rather than treated as a bug to keep chasing.
4. Phase G: aggregate the metrics JSON files across conditions into the actual accuracy/failure-rate comparison for the writeup.

## Open Decisions From PLAN.md Section 8

- Model: Groq `openai/gpt-oss-120b`, not NVIDIA NIM.
- Benchmark choice: resolved — real SQuAD-embedded S-NIAH for RLM-dependent conditions (with the recursion-scale limitation documented above), real AIME 2025 for RSA-alone conditions.
- Final main-run `N`/`K`/`T`: still MVP defaults `N=4`, `K=2`, `T=2`.
