# Three-way README evaluation — 2026-11-14

The combined method did **not** outperform both baselines in this run.
All three conditions used the same 11 S-NIAH real-context items and unchanged
configuration: Groq `openai/gpt-oss-120b`, low reasoning, 1000 completion tokens,
N=3, K=2, T=1, one synthesis, aggregation temperature 0.7, RLM six iterations.
No predictions or scores were edited to favor a method.

| Condition | Existing scorer | Strict exact match | Mean seconds/item |
|---|---:|---:|---:|
| RLM baseline | 4/11 (36.4%) | 2/11 (18.2%) | 39.1 |
| RSA alone | 5/11 (45.5%) | 5/11 (45.5%) | 48.3 |
| RLM + RSA combined | 3/11 (27.3%) | 3/11 (27.3%) | 50.9 |

The existing scorer permits substring containment and numeric extraction;
strict exact match is calculated separately from the saved raw predictions.
Strict combined-vs-RLM had two wins and one loss (paired p=1.0).
Strict combined-vs-RSA had one win and three losses (paired p=0.625).
This small single run does not establish a general ranking or an aggregation
benefit independent of retrieval and provider errors.

## Commands used

Activated the existing Python 3.11 `thesis-rlm` environment and ran the README
entrypoints, keeping the proxy running in a separate terminal:

```powershell
python -m src.proxy_server
python -m experiments.run_baseline_rlm
python -m experiments.run_baseline_rsa --benchmark long_context
python -m experiments.run_combined
python -m experiments.compare_runs results/metrics/baseline_rlm_2026-11-14_18-00-41.json results/metrics/baseline_rsa_long_context_2026-11-14_18-09-03.json results/metrics/combined_2026-11-14_18-20-24.json
```

The baseline initially crashed before any API call because Rich attempted to
print Unicode through Windows cp1252. The shared RLM runner now selects UTF-8
stdout; the same README command then ran to completion. No generation behavior
was changed during the three successful runs.

## Observed failures

- RLM baseline: one API bad-request failure; one example used two verification
  calls, and another returned without verification. Errors and noncompliance
  are retained in the results.
- RSA: five long-context items failed after fallback reached NVIDIA NIM.
  NIM returned HTTP 410 explicitly stating `minimaxai/minimax-m3` retired on
  2026-09-09. Changing that model mid-evaluation would change the comparison,
  so its configuration was preserved.
- Combined: six proxy requests completed, with 24 successful logical upstream
  aggregation calls. The final item generated three failed proxy requests,
  because the OpenAI proxy client retried server errors. Proxy logs show an
  active Groq quota/rate-limit error, HTTP 413 from the additional Groq
  backends, then HTTP 410 from the retired NIM model.
- Five combined items lack a recorded successful verification call, including
  the final failed call. At least one subcall omitted the supporting passage:
  the Rhine question was sent without evidence and produced `Lorelei rock`
  instead of `Middle Rhine Valley`. Two outputs contained unexecuted REPL
  code, one was empty, and the final output was `Error: Internal Server Error`.

Failure counters in source metrics do not fully capture malformed answers or
error strings returned by RLM. Consult predictions, protocol flags and proxy
failures together. Proxy accounting excludes failed partial work and retry
attempts; RSA usage remains a word-count estimate. Latencies include provider
waits and should not be treated as isolated inference-speed measurements.

## Artifacts and next engineering priorities

`metrics/three_way_comparison.json` checks the matching IDs, questions, answers
and shared configuration, and contains every prediction plus protocol flags.
The three source files named in the command above preserve all raw results.

Before claiming improvement, expose the question explicitly to the RLM root,
enforce evidence-bearing verification and valid final output in code, and
replace or remove the retired NIM fallback. Preserve these results and rerun
all three conditions after those changes. This run is an end-to-end test of
the current configured pipeline, with multiple protocol violations, rather
than a clean causal test of aggregation alone.
