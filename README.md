# Improving Sub-Call Reliability in Recursive Language Models via Population-Based Self-Aggregation

Thesis MVP. Tests whether Recursive Language Model (RLM) sub-calls become more
reliable when each sub-call is routed through an RSA-style population
aggregation layer, instead of a single one-shot query.

```
RLM root call (depth 0)  ──────────────►  Groq (same-model key fallback)
RLM verification       ──────────────►  local proxy  ──► N candidates ──► T
                                                            aggregation rounds
                                                            ──► Groq
                                                            ──► 1 final answer
```

`rlm/` and `RSA/` are cloned reference libraries and are never modified. All
project code lives in `src/`, `experiments/`, `data/`, and `results/`. See
`PLAN.md` for the full design rationale and `Progress.md` for current status.

## Compact benchmark and enforced verification

The frozen 12-item evaluation scored **11/12 strict matches for combined**
versus **9/12 for each baseline**, with zero execution failures. This is one
small evaluation, not a general superiority result. See
[the complete report](results/CompactEvaluation-2026-11-14.md) and
[the compact evaluation charts](results/graphs/compact_eval/index.md).

The current protocol gives the question explicitly to the RLM root and accepts
only a successful evidence-verified answer. Both RLM conditions use identical
orchestration; their verification route is the experimental difference.
For small contexts the root preserves the complete context. For larger inputs
it selects verbatim evidence within the budget. Any full-context fallback is
recorded separately; this is not evidence that decomposition improved accuracy.

The compact benchmark uses fresh SQuAD v1.1 articles excluded from earlier
experiments: three development and 12 evaluation items, with fixed selection
rules and hashes frozen before evaluation. Its largest context is 661 words /
4168 UTF-8 bytes. See [dataset provenance](data/compact_benchmark.md).
Scoring accepts all official answer aliases symmetrically and reports strict
exact match separately from token F1 and the historical scorer.

Select the evaluation profile without changing API keys or model name:

```powershell
python -m experiments.configure_compact --split eval
```

This updates public `.env` settings, enables full runs, and selects
`data/compact_qa_eval.json`. It keeps the default N=3, K=2, T=1 budget and
disables cross-provider fallback, so Groq keys retain the same model. Paid
accounts still have provider limits; the input-character preflight is an
operational guard, not an exact model tokenizer. The retired NIM model is not
used by this profile. Use `--show` to inspect settings without applying them.

Start the proxy in one activated `thesis-rlm` terminal, then run all three
commands in another terminal:

```powershell
python -m src.proxy_server
```

```powershell
python -m experiments.run_baseline_rlm
python -m experiments.run_baseline_rsa --benchmark long_context
python -m experiments.run_combined
```

New metrics go to `results/metrics/compact_eval/`; logs go to
`results/logs/compact_eval/`. Substitute the generated filenames below:

```powershell
python -m experiments.compare_runs results/metrics/compact_eval/baseline_rlm_<timestamp>.json results/metrics/compact_eval/baseline_rsa_long_context_<timestamp>.json results/metrics/compact_eval/combined_<timestamp>.json --output results/metrics/compact_eval/three_way_comparison.json
python -m experiments.plot_results --comparison results/metrics/compact_eval/three_way_comparison.json --output-dir results/graphs/compact_eval --proxy-log results/logs/compact_eval/proxy_server.log
```

For a development check, use `python -m experiments.configure_compact --split dev`
and the same three commands; outputs go to the corresponding `compact_dev`
directories. Restart the proxy whenever changing profiles. Preserve old results
and report the full evaluation set, including failures, whether it wins or loses.

## Reliability update (2026-11-14)

Fallback now covers RLM root calls, baseline subcalls, RSA, and the proxy.
The final single synthesis sees all candidates, preserves the conversation,
and uses complete-answer voting with a strict majority guard. The default
budget remains four calls. See [ReliabilityReview.md](ReliabilityReview.md)
for validation and the limits of current evidence.

Activate the Python 3.11 `thesis-rlm` environment before these commands:

```powershell
python -m unittest discover -s tests -v
python -m experiments.check_backends --live
python -m experiments.run_baseline_rsa --benchmark long_context
python -m experiments.compare_aggregation results/metrics/<rsa-run>.json
```

The backend check sends one small request per Groq account. The comparison
makes no API calls and reports strict exact match, token F1 and paired wins
against the first candidate and ordinary majority voting. It preserves source
metrics. For a three-way comparison, run RSA with `--benchmark long_context`
and both RLM conditions with identical items and settings. Start the proxy with
`python -m src.proxy_server` before running combined. Historical runs cannot
establish the revised method's superiority.

## Setup

```
conda create -n thesis-rlm python=3.11 -y
conda activate thesis-rlm
cd Thesis
pip install -r requirements.txt
pip install -e ./rlm
```

Copy `.env.example` to `.env` and fill in a real `GROQ_API_KEY` (and optional
`GROQ_API_KEY2` / `GROQ_API_KEY3`). The compact profile uses the same Groq model
across all accounts and does not require NVIDIA NIM. Never commit `.env`.

## Datasets

Use the compact QA files for the current matched comparison. Older datasets
remain available for historical analysis and separate reasoning experiments:

- `data/compact_qa_dev.json` and `data/compact_qa_eval.json` — the current
  development/evaluation split. Contexts preserve complete evidence and
  relevant distractors within the request budget. Regenerate with
  `python -m src.compact_benchmark` using the retained official source file.

- `data/aime_2025_subset.json` — the real AIME 2025 problem set (30 problems).
  Used by `run_baseline_rsa.py` and `run_ablation.py`, since these exercise
  the aggregator alone and don't need long context.
- `data/s_niah_subset.json` and `data/s_niah_real_subset.json` — historical
  synthetic and real-text haystack benchmarks. These exposed the request-size
  and orchestration failures documented in the old reports. Legacy generators
  write to the configured benchmark path; do not run them under the compact
  profile, where they could overwrite the compact dataset.

## Running an experiment

For the matched three-way comparison, activate `thesis-rlm`, start the proxy
in one terminal, and leave it running:

```powershell
python -m src.proxy_server
```

Then run these commands in a second terminal without changing `.env` between
conditions. RSA must use `long_context` to match the RLM dataset:

```powershell
python -m experiments.run_baseline_rlm
python -m experiments.run_baseline_rsa --benchmark long_context
python -m experiments.run_combined
```

Compare the three newly written metrics files, substituting their timestamps:

```powershell
python -m experiments.compare_runs results/metrics/baseline_rlm_<timestamp>.json results/metrics/baseline_rsa_long_context_<timestamp>.json results/metrics/combined_<timestamp>.json
```

The comparison checks that items and shared settings match and writes
`results/metrics/three_way_comparison.json`. It reports both the existing
accuracy metric and stricter exact match, plus token F1, failures, mean latency
and whether the required verification calls were recorded.

## Generating graphs

Activate `thesis-rlm` and install the project dependencies (including Matplotlib):

```powershell
pip install -r requirements.txt
```

After generating `results/metrics/three_way_comparison.json` with the comparison
command above, run:

```powershell
python -m experiments.plot_results
```

The no-argument plotting command uses the historical root comparison file.
For the current compact evaluation, use the explicit `--comparison`,
`--output-dir` and `--proxy-log` command in the compact benchmark section above.

Charts are saved as **PNG only**, grouped by evaluation beneath
**`results/graphs/`**: `historical_eval/` for the old comparison and
`compact_eval/` for the current compact evaluation. The output folder is
selected from the comparison path unless `--output-dir` is supplied.
Open [the chart gallery](results/graphs/index.md) to browse them.
`chart_data.json` records the source files and plotted values. Generation is
offline: it makes no API calls and preserves the original predictions/results.

The charts cover accuracy under both scorers, token F1, latency by item and
distribution, per-item correctness, output failures, verification compliance,
accuracy by context tier, paired wins/losses, proxy workload, and provider
HTTP responses. Provider log events are filtered to the combined run's time
window; root-model and standalone RSA calls are outside that log's coverage.
The plots distinguish successful logical calls from logged HTTP attempts and
do not present word-count token estimates as billing or dollar cost.

To select another comparison, output folder, or proxy log:

```powershell
python -m experiments.plot_results --comparison results/metrics/three_way_comparison.json --output-dir results/graphs/historical_eval --proxy-log results/logs/proxy_server.log
```

The comparison must reference three matching source metric files. If the proxy
log is missing, the metric charts still render and the provider log chart is
omitted. Rerunning refreshes the same PNG filenames and removes matching old
SVG exports instead of creating duplicate formats.

## Run limits and other experiments

Each script prints an estimated NIM call count before running, and refuses
to proceed past `LARGE_RUN_CALL_THRESHOLD` (default 10) unless
`CONFIRM_LARGE_RUN=yes` is set in `.env`. `MAX_EXAMPLES_PER_RUN` (default 3)
caps how many examples are used, so a fresh clone stays cheap to smoke-test.

```
python -m experiments.run_baseline_rlm
python -m experiments.run_baseline_rsa
python -m experiments.run_combined
python -m experiments.run_ablation
```

Raise `MAX_EXAMPLES_PER_RUN` and/or `CONFIRM_LARGE_RUN=yes` in `.env` once a
smoke-test run looks correct, before running the full benchmark.

Metrics from each run are written to `results/metrics/`; RLM's own logs go
to `results/logs/`.

## Project status

See `Progress.md` for exactly what's built, what's verified, and what's
still blocked.
