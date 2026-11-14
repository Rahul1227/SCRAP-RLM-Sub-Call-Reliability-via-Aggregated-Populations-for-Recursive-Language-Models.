# Phase 2 Changes: Fair, Auditable, Free-Tier-Aware Evaluation

## The problem identified

The original experiment could not support the thesis claim that **RLM + RSA is
better than either component alone**.

1. RLM's saved trajectories showed `rlm_calls: []` for the S-NIAH runs. The
   proxy therefore received no requests, so the "combined" condition was often
   just RLM alone.
2. RSA-alone used AIME while RLM and combined used S-NIAH. Accuracy across those
   different tasks is not a valid three-way comparison.
3. The proxy exposed one response to RLM but made many upstream model calls. Its
   previous usage estimate could be mistaken for the real cost of aggregation.
4. The original default RSA configuration (`N=4`, `T=2`) spent 12 upstream calls
   for every proxy request. That is impractical for a free-tier Groq evaluation.

The changes below fix the experiment design and measurement. They do **not**
guarantee that a result will favour the combined method; the final conclusion
must follow the measured results.

## Revised experimental question

On the same fixed S-NIAH long-context examples and with the same provider,
model, decoding settings, RLM limits, and scoring:

| Condition | What handles the task | Verification/sub-call route |
|---|---|---|
| `baseline_rlm` | RLM | One required `llm_query` goes straight to Groq/NIM. |
| `baseline_rsa_long_context` | RSA-style aggregator only | The original long-context prompt is aggregated directly; no RLM/REPL. |
| `combined` | RLM plus RSA proxy | The same required RLM `llm_query` is sent to the local proxy, which produces a population and synthesizes it. |

The RLM conditions receive the same evaluation instruction: before returning an
answer, perform exactly one evidence-verification `llm_query`. This prevents
the combined proxy from being silently bypassed. The direct RSA condition gets
the same context and question but no RLM-specific REPL instruction.

## Implemented changes

### 0. Post-run reliability corrections

The first matched run showed two implementation-level weaknesses, not evidence
that should be hidden or re-labelled:

- RLM's default orchestration addendum explicitly permits skipping sub-calls
  when it judges a task easy. It overrode the earlier user-level instruction
  on two examples. Both RLM conditions now use the same controlled system
  protocol and disable that conflicting addendum. The protocol requires the
  model to locate a supporting passage and send that passage plus the question
  in exactly one `llm_query`; it must not send an unrelated context tail.
- With the free-tier one-synthesis setting, a lone synthesizer could disagree
  with an independent 2-of-3 initial candidate majority. The aggregator now
  returns that initial majority when it disagrees with the synthesis. This
  ground-truth-blind consensus guard is applied uniformly and is recorded as
  `selection_source` for RSA-alone runs.

These are method changes. All three baselines must be rerun from scratch after
them; they must not be compared with the earlier result files.

### 1. Forced, comparable sub-call opportunity

`experiments/run_combined.py`

- `build_prompt()` now requires one RLM `llm_query` verification before the
  answer is submitted.
- The existing RLM depth routing then makes the contrast clean: baseline RLM
  sends that call to the active provider; combined sends it to the proxy.
- `count_recorded_subcalls()` records the number of calls captured in RLM's
  trajectory for every RLM example.
- Both RLM conditions set their direct depth-1 sub-call temperature to
  `AGGREGATION_TEMPERATURE`; aggregation candidates use that same setting.
- The combined runner resets and reads proxy metrics so it fails early when
  the local proxy is not running rather than accidentally producing an invalid
  combined run.

`experiments/run_baseline_rlm.py`

- Now stores the same `rlm_subcalls` evidence for the direct-RLM condition.

### 2. Same-dataset RSA-alone baseline

`experiments/run_baseline_rsa.py`

- Adds `--benchmark long_context`.
- `python -m experiments.run_baseline_rsa --benchmark long_context` writes
  `baseline_rsa_long_context_*.json` using the exact S-NIAH items selected by
  the RLM conditions.
- The old default (`--benchmark aime`) remains available for the RSA-only
  AIME analysis and ablation.

### 3. Honest aggregation telemetry

`src/proxy_server.py`

- Adds `GET /metrics` and `POST /metrics/reset` for local evaluation only.
- Records proxy requests, exact upstream aggregation-call count, failures, and
  proxy elapsed time under a lock.
- `combined` metrics include cumulative proxy counters in each example and a
  final `summary.proxy` object. These are separate from RLM's OpenAI-style
  response usage and must be used when reporting combined-method cost.

### 4. Free-tier default budget

`src/config.py` and `.env.example`

- Default Groq reasoning effort: `low`.
- Default maximum completion: `1000` tokens.
- Default aggregation: `N=3`, `K=2`, `T=1`, with one synthesis output per
  round (`AGGREGATION_OUTPUTS_PER_ROUND=1`).
- This uses **4 upstream calls per proxy request**: 3 independent candidates
  plus 1 synthesis. The prior default used 12.
- Multi-round settings remain possible, but if `NUM_ROUNDS > 1`, the number of
  outputs per round must be at least `AGGREGATION_K`; otherwise later rounds
  cannot sample a group of size `K`.
- Call confirmations now count the proxy multiplier. They are conservative:
  extra RLM iterations can still add direct calls.

## Recommended low-cost run order

Do not alter model, reasoning effort, RLM limits, population settings, or the
selected dataset between conditions.

## Provider fallback behavior

`NIMClient` now supports ordered backend fallback:

```text
active backend  ->  GROQ_API_KEY2  ->  GROQ_API_KEY3  ->  other provider
```

A message that explicitly indicates permanent quota exhaustion (for example,
"daily quota" or "credits exhausted") switches immediately to the next
configured backend. Ordinary transient `429` rate limits retain bounded
retry/backoff behavior. Missing keys are skipped, and duplicate backends are
removed from the chain.

1. In `.env`, start with `MAX_EXAMPLES_PER_RUN=2` and
   `CONFIRM_LARGE_RUN=yes` only after reviewing the printed estimate.
2. Start the proxy in one terminal:

   ```powershell
   python -m src.proxy_server
   ```

3. In a second terminal, run the paired RLM conditions on the same two items:

   ```powershell
   python -m experiments.run_baseline_rlm
   python -m experiments.run_combined
   ```

4. Run RSA-alone on those same long-context items:

   ```powershell
   python -m experiments.run_baseline_rsa --benchmark long_context
   ```

5. Inspect the generated JSON before spending more quota. For every combined
   example, confirm `rlm_subcalls >= 1`, `proxy_requests >= 1`, and
   `proxy_upstream_calls >= 4`. If not, exclude that run as an implementation
   failure rather than treating it as evidence about RSA.
6. Only then raise `MAX_EXAMPLES_PER_RUN` to the full 11-item set, preserving
   every configuration value. Report accuracy, extraction-failure rate,
   `rlm_subcalls`, `summary.proxy.upstream_calls`, and elapsed time—not
   accuracy alone.

## Thesis-safe interpretation

The defensible claim is conditional: *under a matched, forced-sub-call
long-context protocol, RSA aggregation improved (or did not improve) RLM's
sub-call reliability for this model and benchmark at the measured extra cost.*

Do not claim a general superiority result from a small/free-tier sample. A
combined result is credible only if the metric files show that aggregation was
actually invoked and the same examples were used in all three conditions.
