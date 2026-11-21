# SCRAP: Sub-Call Reliability via Aggregated Populations for Recursive Language Models

The thesis figure package is now in [final graphs](<final graphs/index.html>).
Start the next thesis-writing session with the
[Phase I thesis handoff](<final graphs/THESIS_HANDOFF.md>): it records the agreed
scope, dataset, measured results, figure plan, limitations and Phase II future
work. Figures 1–11 describe the original compact QA evaluation; figure 13 shows
the two recorded five-family benchmark runs. The
[expanded resource report](<final graphs/report.md>) and CSV/JSON exports retain
the measured evidence and explicit historical token-cost assumptions.

This thesis prototype asks a practical question: **does an RLM give more reliable
answers when its verification call uses several candidate answers and a synthesis
step instead of one model response?**

The project runs three methods on the same questions, saves their predictions and
API measurements, compares the results, and produces PNG charts. It uses hosted
model APIs, so a local GPU is not required.

The experiments use Groq
`openai/gpt-oss-120b`. The original large-context experiments are retained as
historical evidence. This README is the main project guide; the earlier root
planning and progress documents have been consolidated here and remain available
in Git history.

The new [five-family compact benchmark guide](data/multibench.md) adds single-
and multiple-needle retrieval, variable tracking, filtered aggregation, and
previously unused SQuAD QA. It provides frozen development/evaluation splits,
isolated matched runs, conservative request budgets, and multidimensional PNG
figures with paired statistics. These are compact task adaptations, rather than
official long-context benchmark scores. The earlier results below are preserved.
The numbered sections retain the earlier compact-QA experiment and its supported
configuration; use the linked guide for the five-family suite.

The [existing multi-evidence challenge](data/challenge_qa.md) contains ten
development and thirty evaluation questions covering temporal updates, multi-hop
joins, conditional aggregation, source precedence and ordered constraints.
The [21 November continuation protocol](results/CombinedImprovementProtocol-2026-11-21.md)
tests aggregation `evidence-consensus-v3` with Combined first. Candidate checks
now cover relationships and disqualifying records; consensus preserves exact
identifier distinctions and requested list order. Both RSA and Combined use the
same improved aggregator, still with three candidates and one synthesis.
Historical scores and frozen task files are preserved. The new source-only
dataset audit validates references against visible context and question without
rewriting any files:

```powershell
python -m src.challenge_benchmark --audit-only
```

New matched runs check source fingerprints before and after each method. The
typed challenge analyzer enforces the declared RLM limits, aggregation version
agreement, complete coverage and valid resource accounting. See the
[continuation audit](results/ContinuationAudit-2026-11-21.md) for the incomplete
prior smoke attempt and reproduction commands. New experiment outcomes are
reported separately from the earlier compact and multibench evidence.

The completed [21 November development comparison](results/graphs/challenge_dev/challenge_improved_2026-11-21_dev_network/analysis.md)
scored **10/10 for all three methods**, with zero execution failures. Recorded
tokens were 18,348 RLM, 51,202 RSA and 58,169 Combined. This validates execution
and exposes a development ceiling; it does not establish a Combined accuracy
gain. The initial sandbox connection-failure attempt remains preserved under
its separate run ID.

For one fresh 30-question evaluation and detailed graphs covering quality, time,
cost, tokens, LLM calls and retries across all five benchmark families:

```powershell
python -m experiments.run_multibench --split eval --run-id single_eval_2026-11-17
python -m experiments.analyze_detailed --dataset results/metrics/multibench_eval/single_eval_2026-11-17/dataset.json --run-manifest results/metrics/multibench_eval/single_eval_2026-11-17/run_manifest.json --output-dir results/graphs/multibench_eval/single_eval_2026-11-17 --input-usd-per-million 0.15 --output-usd-per-million 0.60 --pricing-source https://console.groq.com/docs/model/openai/gpt-oss-120b
```

Use a new run ID for another evaluation. The second command is entirely offline
and can regenerate the report without model requests. It exports 20 PNG figures,
a gallery, detailed Markdown reports, and per-item, per-method, per-benchmark,
length, depth and difficulty CSVs. Prices are explicit uniform uncached token-rate
estimates; they do not represent an invoice or account charges. The example rates
were checked against the linked Groq model page on 2026-11-17.

New RLM runs retain direct logical calls, physical attempts and provider-reported
tokens from unsuccessful attempts separately from successful RLM trajectories.
Combined analysis adds upstream proxy work once, using differences between
cumulative counters. Historical runs still disclose missing retry telemetry.

The completed **2026-11-17 single evaluation** scored **29/30 RLM, 27/30 RSA,
and 28/30 Combined**, with zero execution failures. The disclosed list-format
diagnostic raises Combined to 29/30 without changing its primary score. Overall
paired comparisons are not statistically significant. RLM used fewer recorded
tokens and upstream attempts in this run. See the [20-figure gallery](results/graphs/multibench_eval/single_eval_2026-11-17/index.md)
and [detailed quality/resource report](results/graphs/multibench_eval/single_eval_2026-11-17/detailed_analysis.md).

### Reliability and defense improvements

The [defense protocol](docs/defense_protocol.md) separates the current evidence
from a prospective test of the hypothesis. It specifies equal-call controls,
mechanism ablations, repeated measurements, task-aware scoring and criteria for
a practical gain. These controls and the larger proposed dataset are future
experiments, not results already obtained. The new `src/task_scoring.py` parser
is available for development validation; historical primary scores stay frozen.

Checkpoints and run manifests now use atomic replacement. Failed executions
cannot score as correct in the shared comparator. New runs validate the consensus
guard and RLM limits, retain dependency versions and method order, and reject
truncated, filtered or tool-call completions as final answers. Historical missing
configuration fields are disclosed rather than reconstructed.

Rebuild time, tokens, inference attempts and per-correct-answer resource analysis
without any model requests:

```powershell
python -m experiments.analyze_efficiency --dataset results/metrics/multibench_eval/matched_v1/dataset.json --run-manifest results/metrics/multibench_eval/matched_v1/run_manifest.json --output-dir results/efficiency/matched_v1_review
```

The report includes mean/median/p95 item latency, retry coverage, paired resource
differences and Pareto comparisons. Supply both `--input-usd-per-million` and
`--output-usd-per-million` for an explicit uniform price scenario. Omitted prices
remain unknown; token estimates do not represent an invoice. Historical direct
RLM retries and failed-trajectory usage are incomplete, and latency includes
unequal client pacing. These limits prevent a complete billing or pure inference
speed claim. See the [resource report](results/efficiency/matched_v1_review/report.md).

Plan six repetitions with all six method orders (no inference by default):

```powershell
python -m experiments.run_repeated --split eval --repeats 6 --run-id defense_repeated_v1 --dry-run
```

Add `--execute` to collect the planned series. It needs at least **1,980** upstream
calls before retries. It measures stochastic stability on the existing 30 items;
it does not create new independent questions or repair the ceiling effect. The
series stops on a process/validation failure and preserves its manifest without
automatically resampling interrupted work. A new held-out suite and the remaining
deadline, shared-pacing, full-accounting and worker-isolation work described in the
defense protocol are still needed for the stronger prospective study.

The [validation record](results/ReliabilityValidation-2026-11-15.md) records
177 passing offline tests, dry-run checks, and remaining engineering limits.

The completed 30-item evaluation produced primary exact match of **96.7%
combined, 93.3% RLM, and 86.7% RSA**, with zero execution failures. A disclosed
ordered-list diagnostic corrects a comma-spacing artifact and puts RLM and
combined level at **96.7%**; no paired comparison is statistically significant.
See the [complete five-family report](results/MultiBenchmarkEvaluation-2026-11-15.md),
[eight PNG figures](results/graphs/multibench_eval/matched_v1/index.md), and
[138-test validation record](results/MultiBenchmarkValidation-2026-11-15.md).

Run a fresh comparison (five development checks, then all 30 evaluation items):

```powershell
python -m experiments.run_multibench --split eval --preflight-smoke --run-id my_run
```

Then generate the report from that run's exact inputs and file selection:

```powershell
python -m experiments.analyze_multibench --dataset results/metrics/multibench_eval/my_run/dataset.json --run-manifest results/metrics/multibench_eval/my_run/run_manifest.json --output-dir results/graphs/multibench_eval/my_run
```

The runner passes its settings to child processes without editing `.env` and
saves predictions after every item. It requires Groq network access. The complete
evaluation requires at least 330 upstream calls; retries can add more. Pacing and
provider quota handling remain necessary even though each input is small.

## Contents

- [1. Earlier compact QA result and what it means](#1-earlier-compact-qa-result-and-what-it-means)
- [2. How the project works](#2-how-the-project-works)
- [3. Repository layout](#3-repository-layout)
- [4. Requirements](#4-requirements)
- [5. Install from a fresh clone](#5-install-from-a-fresh-clone)
- [6. Configure API access](#6-configure-api-access)
- [7. Run tests and check the accounts](#7-run-tests-and-check-the-accounts)
- [8. Rebuild the saved report without API calls](#8-rebuild-the-saved-report-without-api-calls)
- [9. Run a new matched evaluation](#9-run-a-new-matched-evaluation)
- [10. Compare the new runs](#10-compare-the-new-runs)
- [11. Generate PNG graphs](#11-generate-png-graphs)
- [12. Use the development split](#12-use-the-development-split)
- [13. Freeze a new experiment](#13-freeze-a-new-experiment)
- [14. Datasets and regeneration](#14-datasets-and-regeneration)
- [15. Configuration reference](#15-configuration-reference)
- [16. Retries, fallback, and request limits](#16-retries-fallback-and-request-limits)
- [17. Understand the output files](#17-understand-the-output-files)
- [18. Other experiments and utilities](#18-other-experiments-and-utilities)
- [19. Troubleshooting](#19-troubleshooting)
- [20. Development history and remaining work](#20-development-history-and-remaining-work)
- [21. References and data attribution](#21-references-and-data-attribution)

## 1. Earlier compact QA result and what it means

The frozen evaluation contains **12 questions**, separate from the three
development questions. All three methods used the same evaluation items and
model. Every item stayed in the denominator, including incorrect answers.

| Method | Strict exact matches | Strict accuracy | Mean token F1 | Mean time per item |
|---|---:|---:|---:|---:|
| RLM with one direct verifier | 9/12 | 75.0% | 88.15% | 11.76 seconds |
| RSA alone | 9/12 | 75.0% | 87.22% | 21.31 seconds |
| RLM + RSA combined | **11/12** | **91.7%** | **98.68%** | 31.08 seconds |

All methods had zero execution failures in this evaluation. Combined completed
all 12 proxy requests and made 48 successful aggregation calls.

The result is encouraging but narrow. Combined gained two exact matches and lost
none against each baseline. The two-sided paired p-value is **0.5** against each,
so this small sample does **not** establish statistical or general superiority.
Some differences concern precise answer wording rather than new factual
reasoning. For example, `400 Americans` and `400` can communicate the same fact,
but only the latter matches a reference span of `400` exactly.

The compact inputs also fit intact into verification. Both RLM methods passed
the full context on all 12 items; this experiment does not demonstrate a benefit
from decomposing a long document. Combined uses more calls and takes longer.
Its gain should be described as better benchmark answer/output reliability in
this run, with those limitations stated.

Inspect the evidence:

- [Complete evaluation report](results/CompactEvaluation-2026-11-14.md)
- [Machine-readable comparison and every prediction](results/metrics/compact_eval/three_way_comparison.json)
- [Current PNG chart gallery](results/graphs/compact_eval/index.md)
- [Earlier 11-item experiment, including its worse combined result](results/ThreeWayEvaluation-2026-11-14.md)

API sampling is stochastic. Repeating the commands reproduces the method and
measurement process, but does not guarantee the exact same predictions or score.

## 2. How the project works

### RLM, in simple language

An RLM is a language model that can use a Python REPL to inspect source text and
ask another model to answer a smaller question. Here, the source text lives in a
variable named `context`. The question is supplied explicitly to the root model,
so it does not need to search the end of the source just to discover the task.

The root is the controller. A sub-call is the model request used to verify an
answer from evidence. These are separate calls with separate jobs.

### Population aggregation

The RSA-style aggregator generates several independent answers to a request,
then asks the model to synthesize an answer from them and the original evidence.
Candidates are suggestions, not ground truth. The program never supplies the
reference answer to the model.

The default settings are three candidates and one synthesis: **four successful
logical model calls per aggregation request**. The final single synthesis sees
every candidate. Voting keeps dates, units, signs, percentages, and entities
distinct. A consensus guard can preserve an initial strict majority when a
synthesis disagrees; that majority can still be wrong.

### The three conditions

| Condition | Root/controller | Verification or answer route | Default minimum calls per item |
|---|---|---|---:|
| `baseline_rlm` | RLM | One direct model verifier | 2: one root + one verifier |
| `baseline_rsa_long_context` | No RLM | Full task goes directly to the aggregator | 4 |
| `combined` | RLM | One verifier request goes through the aggregation proxy | 5: one root + four aggregation calls |

These are logical call estimates. Extra root iterations and retry attempts add
work. With 12 evaluation items, the minimum successful upstream counts are
24, 48, and 60 respectively, before retries.

```text
RLM baseline
  question + context -> RLM -> verify(evidence) -> Groq -> final answer

RSA baseline
  question + full context -> candidates -> synthesis -> final answer

Combined
  question + context -> RLM -> verify(evidence) -> local proxy
                                                   |
                                                   v
                                          candidates -> synthesis
                                                   |
                                                   v
                                              final answer
```

### Why verification is enforced in code

Earlier experiments showed that asking the root to make a sub-call did not
reliably make it do so. Sometimes the combined method never reached the proxy.
The current project-owned REPL therefore provides `verify(passage)`:

- It checks that the evidence is copied verbatim from the original context.
- It supplies the original question automatically and checks the input budget.
- It accepts only the successful verifier's final answer.
- It rejects empty answers, unexecuted code, and API-error strings.
- It caches a successful verification so repeated calls do not repeat API work.
- It records any budget-checked full-context fallback separately.

Both RLM conditions use the same controlled protocol. Their verification route
is the experimental difference. When context fits the evidence budget, both
prefer `verify(context)` to avoid discarding useful information. The baseline
is consequently a controlled RLM-with-single-verifier condition, not a claim
about every possible off-the-shelf RLM configuration.

`rlm/` and `RSA/` are pinned upstream Git submodules. Project adapters register
clients and the verification environment in memory; their source is not patched.
The upstream RSA GPU evaluation loop is not required for this API-based project.

## 3. Repository layout

```text
Thesis/
  README.md                         Main guide and reproduction instructions
  .env.example                      Public configuration template
  .env                              Your local keys/settings; ignored by Git
  requirements.txt                  Project dependencies
  rlm/                              Pinned upstream RLM submodule
  RSA/                              Pinned RSA reference/scoring submodule
  src/
    config.py                       Read environment configuration
    nim_client.py                   OpenAI-compatible requests, retries, fallback
    rlm_client.py                   Connect RLM to the project's fallback client
    verification_protocol.py        Enforce evidence-based verification
    aggregator.py                   Candidate generation, synthesis, selection
    prompts.py                      Aggregation instructions
    proxy_server.py                 Local OpenAI-compatible aggregation server
    qa_metrics.py                   Strict alias-aware QA exact match and F1
    scoring.py                      Historical and math scoring helpers
    compact_benchmark.py             Reproducible compact dataset construction
  experiments/
    configure_compact.py            Select development/evaluation settings
    run_baseline_rlm.py              RLM + single verifier
    run_baseline_rsa.py              RSA without RLM
    run_combined.py                  RLM + aggregation proxy; shared runner helpers
    compare_runs.py                  Validate and compare three matching runs
    plot_results.py                  PNG-only graphs and galleries
    freeze_evaluation.py             Save settings and source hashes
    check_backends.py                Inspect/check configured API accounts
    compare_aggregation.py           Compare RSA with its candidate controls
    run_ablation.py                  Separate AIME population-size experiment
  data/
    compact_qa_dev.json              Three development items
    compact_qa_eval.json             Twelve evaluation items
    compact_qa_manifest.json         Selection rules, IDs, source/context hashes
    compact_benchmark.md             Data construction and attribution
    squad_dev_v1.1.json              Retained official source corpus
    ...                             Earlier haystack and AIME datasets
  tests/                            Offline regression tests
  results/
    metrics/compact_dev/             Development predictions and measurements
    metrics/compact_eval/            Evaluation predictions, comparison, manifests
    logs/compact_dev/                Development trajectories and proxy log
    logs/compact_eval/               Evaluation trajectories and proxy log
    graphs/compact_eval/             Current PNGs, plotted data, gallery
    graphs/historical_eval/          Earlier comparison PNGs, data, gallery
    ...                             Preserved earlier results and reports
```

Keep new project logic in `src/` or `experiments/`. Keep generated experiment
artifacts under `results/`. Do not edit the upstream submodules to change the
thesis method.

## 4. Requirements

- Git, including the ability to initialize submodules.
- Python **3.11 or newer**. The recorded runs used the `thesis-rlm` conda
  environment on Windows with Python 3.11.
- A Groq API key and network access for live experiments. Additional configured
  Groq keys are optional. NVIDIA NIM is not needed for the compact profile.
- Two terminals for a live combined run: one keeps the proxy running, the other
  runs the experiments.

The commands below use PowerShell. Run them from the repository root. Local
computation is CPU-based; inference happens at the API provider.

The RLM REPL executes model-generated Python on your machine. Use the supplied
benchmark and a suitable local environment; it is not a hardened service for
arbitrary untrusted users.

## 5. Install from a fresh clone

### Get the repository and its reference libraries

```powershell
git clone --recurse-submodules https://github.com/Rahul1227/SCRAP-RLM-Sub-Call-Reliability-via-Aggregated-Populations-for-Recursive-Language-Models..git Thesis
cd Thesis
```

The repository name ends in a period, so the clone URL has two periods before
`git`. Use the URL exactly as shown. Access to this repository may require your
GitHub credentials.

If you already cloned it, enter that folder instead of cloning inside it, then:

```powershell
git submodule update --init --recursive
```

Use the committed submodule revisions. Do not run `git submodule update --remote`
when trying to reproduce the recorded implementation.

### Create and activate Python

Recommended with conda:

```powershell
conda create -n thesis-rlm python=3.11 -y
conda activate thesis-rlm
python --version
```

If `thesis-rlm` already exists, only activate it. Alternatively, with a Python
3.11 installation on Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
```

### Install dependencies

```powershell
python -m pip install -r requirements.txt
python -m pip install -e ./rlm
```

The first command installs the API client, environment reader, server, HTTP
helpers, and Matplotlib. The second installs the pinned RLM library and its
dependencies into the same environment. Do not install or launch the upstream
RSA `vllm` evaluation stack for the main experiment.

## 6. Configure API access

Create `.env` only if it does not already exist:

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Open `.env` in your editor and set your real Groq key. The relevant entries are:

```dotenv
MODEL_PROVIDER=groq
GROQ_API_KEY=your-real-groq-key
GROQ_API_KEY2=
GROQ_API_KEY3=
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL_NAME=openai/gpt-oss-120b
GROQ_REASONING_EFFORT=low
AGGREGATION_SEED=7
NIM_MIN_REQUEST_INTERVAL_SECONDS=5.0
NIM_MAX_RETRIES=8
```

Blank secondary keys are skipped. The key placeholders above are not working
credentials. Never paste real keys into Python files, Markdown, logs, or a
commit. `.env` is ignored; `.env.example` is intentionally public.

Select the current evaluation profile:

```powershell
python -m experiments.configure_compact --split eval
```

This edits public settings in `.env`, preserving your credentials and model
name. It selects all 12 evaluation items, enables full runs with
`CONFIRM_LARGE_RUN=yes`, sets N=3/K=2/T=1 and a 1000-token completion cap, and
uses the `compact_eval` result directories. **It authorizes runs above the
normal call-count threshold; the live commands will spend API requests.**

Inspect what it would set without changing `.env`:

```powershell
python -m experiments.configure_compact --split eval --show
```

The profile preserves some settings such as model name, reasoning effort,
aggregation seed, pacing, and retry count. Use the values above for the recorded
configuration. Existing shell environment variables can override `.env`; avoid
stale manual overrides when switching profiles. Restart the proxy after any
profile, key, model, or aggregation-setting change.

## 7. Run tests and check the accounts

Offline regression tests:

```powershell
python -m unittest discover -s tests -v
```

These use scripted responses and mocked HTTP transport, including local RLM
socket tests. They do not make paid model requests. The current suite has
**81 tests**. It covers account fallback, retries, Unicode context handling,
evidence checks, aggregation, dataset isolation, scoring, comparisons, and PNG
generation. Vendor socket cleanup may emit a `ResourceWarning`; inspect the
final test result to distinguish warnings from failed assertions.

List the configured accounts without sending model requests:

```powershell
python -m experiments.check_backends
```

Check each configured Groq account with one small live request:

```powershell
python -m experiments.check_backends --live
```

The live check intentionally tests each account separately, so a healthy fallback
does not hide a broken or exhausted primary account. A nonzero exit means at
least one checked account failed. It reports labels and usage, not API keys.

## 8. Rebuild the saved report without API calls

You can inspect the committed results before paying for a new evaluation.
After installing dependencies, rebuild the recorded comparison:

```powershell
python -m experiments.compare_runs results/metrics/compact_eval/baseline_rlm_2026-11-14_19-12-58.json results/metrics/compact_eval/baseline_rsa_long_context_2026-11-14_19-16-04.json results/metrics/compact_eval/combined_2026-11-14_19-20-39.json --output results/metrics/compact_eval/three_way_comparison.json
```

Generate the recorded PNG graphs:

```powershell
python -m experiments.plot_results --comparison results/metrics/compact_eval/three_way_comparison.json --proxy-log results/logs/compact_eval/proxy_server.log
```

Open [the current gallery](results/graphs/compact_eval/index.md). Both commands
are offline: they read saved files and do not rerun model inference.

## 9. Run a new matched evaluation

Use the same environment and unchanged `.env` in both terminals. Run the three
methods sequentially so they do not interfere with each other's proxy metrics.

### Terminal A: start the proxy

```powershell
conda activate thesis-rlm
python -m src.proxy_server
```

Run this from the repository root and leave it running. It normally listens at
`http://127.0.0.1:8000`. Startup should report that Uvicorn is running.

In Terminal B, optionally check health:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

### Terminal B: run all three methods

```powershell
conda activate thesis-rlm
python -m experiments.run_baseline_rlm
python -m experiments.run_baseline_rsa --benchmark long_context
python -m experiments.run_combined
```

**Keep `--benchmark long_context` on the RSA command.** The name selects the
shared context-plus-question dataset configured by `SNIAH_BENCHMARK_PATH`,
including the new compact dataset. Without that option, RSA defaults to the
separate AIME math benchmark, which is not a valid three-way QA comparison.

Each runner saves after every example. Under the evaluation profile, expect:

```text
results/metrics/compact_eval/baseline_rlm_<timestamp>.json
results/metrics/compact_eval/baseline_rsa_long_context_<timestamp>.json
results/metrics/compact_eval/combined_<timestamp>.json
```

Logs appear under `results/logs/compact_eval/`. The combined runner resets proxy
telemetry at its start. Do not run two combined evaluations against one proxy
simultaneously. Wait for each runner to finish, including any retries.

When all runs finish, press **Ctrl+C in Terminal A** to stop the proxy. Do not
change the model, item selection, decoding, or scoring between conditions.
The full 12-item set needs at least 132 successful upstream calls across all
three methods; retries and extra root turns can increase that count.

## 10. Compare the new runs

Use the three files written by your new evaluation, not a mixture of historical
and new results. This PowerShell example selects the latest file for each
condition after you have completed all three:

```powershell
$rlmMetrics = (Get-ChildItem results/metrics/compact_eval/baseline_rlm_*.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
$rsaMetrics = (Get-ChildItem results/metrics/compact_eval/baseline_rsa_long_context_*.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
$combinedMetrics = (Get-ChildItem results/metrics/compact_eval/combined_*.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
python -m experiments.compare_runs "$rlmMetrics" "$rsaMetrics" "$combinedMetrics" --output results/metrics/compact_eval/three_way_comparison.json
```

You can also pass explicit filenames, as in the saved-report example above.
The comparison checks ordered IDs, questions, reference aliases, dataset hash,
model and shared settings, and matching RLM protocol settings. It refuses an
incompatible comparison rather than silently joining unrelated runs.

The report contains strict exact match, token F1, historical accuracy, execution
failures, latency, paired wins/losses/ties, p-values, verification compliance,
full-context selection/fallback counts, and usage/proxy measurements.

`combined_higher_strict_accuracy_than_both` describes the observed point scores.
It is separate from the significance field. A higher score on one small run
does not establish a general advantage.

## 11. Generate PNG graphs

For the current evaluation:

```powershell
python -m experiments.plot_results --comparison results/metrics/compact_eval/three_way_comparison.json --proxy-log results/logs/compact_eval/proxy_server.log
```

The output folder is inferred as `results/graphs/compact_eval/`. To choose one:

```powershell
python -m experiments.plot_results --comparison results/metrics/compact_eval/three_way_comparison.json --output-dir results/graphs/compact_eval --proxy-log results/logs/compact_eval/proxy_server.log
```

The historical root comparison has its own shortcut:

```powershell
python -m experiments.plot_results
```

That last command uses `results/metrics/three_way_comparison.json` and writes
`results/graphs/historical_eval/`. It does not automatically choose the newest
compact run.

Charts are **PNG only**. Rerunning refreshes the same filenames and removes
matching old SVG exports. Different datasets stay in different folders, so
their identically named charts are not accidental duplicates.

| Chart | What it shows |
|---|---|
| `01_accuracy_and_f1.png` | Historical scorer versus strict exact match, plus token F1 |
| `02_latency.png` | Time distribution and time per benchmark item |
| `03_correctness_heatmap.png` | Every item's strict correctness for every method |
| `04_reliability_and_verification.png` | Incorrect/invalid/error outputs and verification-call compliance |
| `05_context_tiers.png` | Strict accuracy by dataset tier or compact task type |
| `06_paired_comparisons.png` | Combined wins, ties, losses, and paired test results |
| `07_proxy_accounting.png` | Successful/failed proxy requests and successful aggregation workload |
| `08_provider_http_statuses.png` | Provider HTTP statuses, retry warnings, and fallback switches |

Each folder also contains `index.md` for browsing and `chart_data.json` for
source paths and plotted values. The [top-level gallery](results/graphs/index.md)
links the evaluation folders.

The provider chart reads only proxy logs inside the combined run's time window.
It does not include direct RLM-root or standalone RSA HTTP traffic. If the proxy
log is unavailable, the other charts still render and the log chart is omitted
from the new gallery. Use that gallery/manifest to identify the current outputs.

## 12. Use the development split

Use development questions for debugging and protocol changes before evaluating:

```powershell
python -m experiments.configure_compact --split dev
```

Restart the proxy, then run the same three experiment commands from section 9.
The dataset now has three items, and outputs go to `compact_dev` directories.
For comparisons and graphs, use the three development filenames and:

```text
comparison output: results/metrics/compact_dev/three_way_comparison.json
proxy log:        results/logs/compact_dev/proxy_server.log
graph output:     results/graphs/compact_dev/
```

When development is complete, switch back with `--split eval`, restart the
proxy, and run all evaluation items with the frozen method. The recorded final
development checks were 3/3 for each method. Earlier development failures are
retained, including the Unicode and native-tool generation failures that led
to general implementation fixes.

## 13. Freeze a new experiment

The published evaluation has a pre-run record at
[method_manifest.json](results/metrics/compact_eval/method_manifest.json), plus
[an integrity audit](results/metrics/compact_eval/evaluation_integrity.json).
These record settings, dataset hashes, source hashes, and the distinction between
evaluation code and later plotting-only edits.

The validated implementation snapshot is Git commit `df5457f`. The subsequent
documentation cleanup is a separate commit, so earlier notes and source text
remain recoverable when checking the frozen experiment's provenance.

For a new study, select the desired profile, then give `RESULTS_METRICS_DIR` and
`RESULTS_LOG_DIR` fresh folder names in `.env`, for example:

```dotenv
RESULTS_METRICS_DIR=results/metrics/compact_eval_repeat_01
RESULTS_LOG_DIR=results/logs/compact_eval_repeat_01
```

Then record the method **before** starting the runs:

```powershell
python -m experiments.freeze_evaluation
```

This refuses to overwrite an existing manifest. Use a genuinely new directory
for a new method rather than editing a previous frozen record. Restart the
proxy after changing result/log directories. Use those same directories when
comparing and plotting. Running `configure_compact` again resets directories
to its standard profile values, so apply custom paths afterward.

The compact evaluation source was frozen before any evaluation responses were
used. Do not select a favorable subset or rerun only failed items to replace a
score. Preserve all outcomes and use a separate development process for changes.

## 14. Datasets and regeneration

### Current compact QA benchmark

The benchmark comes from the official SQuAD v1.1 development corpus. It uses
three development articles and twelve different evaluation articles, excluding
all eleven article titles evaluated earlier in this project. Selection is
fixed by seed `20261114` and documented rules, not by model outputs.

Each context contains the complete evidence paragraph and up to four relevant
same-article distractors. The construction limits are 700 words and 4200 UTF-8
bytes; the actual maximum is 661 words and 4168 bytes. All valid official answer
aliases are kept for scoring. Gold labels, aliases, and supporting-paragraph
metadata are not included in the model request.

Read [data/compact_benchmark.md](data/compact_benchmark.md) for selection,
attribution, and the difference between project-held-out articles and model
pretraining data. This is not the official hidden SQuAD test set.

The source corpus and generated files are included. To regenerate the same
selection from the retained source:

```powershell
python -m src.compact_benchmark
```

To generate into a separate folder without replacing the published data:

```powershell
python -m src.compact_benchmark --source data/squad_dev_v1.1.json --output-dir data/compact_rebuild --seed 20261114 --dev-count 3 --eval-count 12
```

If the retained source file is missing, download the official copy first:

```powershell
Invoke-WebRequest -Uri https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json -OutFile data/squad_dev_v1.1.json
```

The manifest records the source hash and each constructed context hash. Do not
regenerate with new settings midway through a matched evaluation.

### Earlier benchmarks

`data/s_niah_subset.json` is the original synthetic needle-in-a-haystack task.
RLM could often solve it using Python searches without a model sub-call.
`data/s_niah_real_subset.json` embeds real QA evidence in larger padded contexts;
it exposed oversized requests and unreliable delegation under the old protocol.

`data/aime_2025_subset.json` contains 30 AIME 2025 math questions. It supports a
separate reasoning/RSA experiment and is not interchangeable with compact QA.

Legacy haystack generators write to the configured benchmark path. **Do not run
them under the compact profile**, where that path points at the compact data.
Use the compact generator above for the current experiment.

## 15. Configuration reference

Configuration is read by `src/config.py` from environment variables and `.env`.
The `NIM_` prefix on several client controls is historical; those controls also
apply when using Groq.

| Setting | Recorded compact value | Meaning |
|---|---|---|
| `MODEL_PROVIDER` | `groq` | Active provider |
| `GROQ_MODEL_NAME` | `openai/gpt-oss-120b` | Same model across Groq fallback keys |
| `GROQ_REASONING_EFFORT` | `low` | Provider reasoning setting |
| `ALLOW_CROSS_PROVIDER_FALLBACK` | `false` | Prevent an unnoticed provider/model change |
| `SNIAH_BENCHMARK_PATH` | `data/compact_qa_eval.json` | Shared QA input file; legacy variable name |
| `MAX_EXAMPLES_PER_RUN` | `0` | Use all items; positive values cap/spread selection |
| `CONFIRM_LARGE_RUN` | `yes` | Allow estimates over the default 10-call threshold |
| `MODEL_MAX_COMPLETION_TOKENS` | `1000` | Completion allowance per upstream request |
| `MODEL_MAX_INPUT_CHARACTERS` | `16000` | Operational request-size preflight; not exact tokens |
| `POPULATION_SIZE` | `3` | Independent initial candidates, N |
| `AGGREGATION_K` | `2` | Sampling group size for applicable aggregation rounds |
| `NUM_ROUNDS` | `1` | Synthesis rounds, T |
| `AGGREGATION_OUTPUTS_PER_ROUND` | `1` | New answers produced in each round |
| `AGGREGATION_TEMPERATURE` | `0.7` | Candidate/synthesis and direct verifier sampling |
| `AGGREGATION_SEED` | `7` | Python candidate-sampling seed; not a guarantee of deterministic API output |
| `CONSENSUS_GUARD_MIN_VOTES` | `2` | Minimum guard votes; a strict majority is also required |
| `RLM_MAX_ITERATIONS` | `4` | Maximum controller iterations under the profile |
| `RLM_MAX_DEPTH` | `2` | Existing RLM depth setting |
| `NIM_MAX_CONCURRENCY` | `1` | Simultaneous upstream requests per client |
| `NIM_MIN_REQUEST_INTERVAL_SECONDS` | `5.0` | Client pacing between requests |
| `NIM_MAX_RETRIES` | `8` | Bounded transient retry allowance |
| `NIM_INITIAL_BACKOFF_SECONDS` | `2.0` | Initial retry delay |
| `NIM_BACKOFF_MULTIPLIER` | `2.0` | Exponential delay multiplier |
| `NIM_MAX_BACKOFF_SECONDS` | `120.0` | Retry-wait budget |
| `PROXY_HOST` / `PROXY_PORT` | `127.0.0.1` / `8000` | Local server address |
| `PROXY_BASE_URL` | `http://127.0.0.1:8000/v1` | OpenAI-compatible proxy URL |
| `RESULTS_METRICS_DIR` | `results/metrics/compact_eval` | Current metrics directory |
| `RESULTS_LOG_DIR` | `results/logs/compact_eval` | Current log directory |

Root temperature is fixed to 0.0 in the shared RLM runner, independently of
verifier sampling. Evidence supplied to `verify` is limited to 8000 characters.
For the final single synthesis, all current candidates are included even though
K is 2. With multiple rounds, `AGGREGATION_OUTPUTS_PER_ROUND` must be at least K
so the next round can sample a full group.

Aggregation call count per request is:

```text
N + (outputs_per_round * T)
3 + (1 * 1) = 4 with the compact profile
```

Increasing N, T, or outputs increases requests and usually latency. Change them
for a separately named experiment, not between its three conditions.

## 16. Retries, fallback, and request limits

With the compact Groq profile, the client tries configured same-model accounts
in order: primary Groq key, key 2, key 3. Missing and duplicate entries are
skipped. It does not switch models simply to finish an evaluation.

Account/authentication/billing and recognized permanent quota problems can move
immediately to the next backend. Transient rate limits, network/server failures,
empty completions, and narrowly recognized `tool_use_failed` generation errors
receive bounded retry handling. Provider retry headers take priority over a
guessed delay. If a required wait exceeds the budget, the client switches or
raises rather than retrying too early. Generic malformed requests still fail.

HTTP 413 is different from a temporary 429: repeating an unchanged oversized
request on the same account is not fixed by waiting. The client can try a
different configured account for that request without permanently stranding
later, smaller requests there. It does not silently truncate source evidence.

Paid accounts still have limits, and keys within one organization can share
those limits. Character counts, model context size, and provider token/rate
limits are different concepts. The compact dataset reduces input size; it does
not make API quotas disappear.

The historical NVIDIA model `minimaxai/minimax-m3` returned HTTP 410 because it
was retired. It is not used by the compact profile. If experimenting with NIM,
first configure and verify an available model and deliberately opt into any
cross-provider fallback. That is a different experiment and must be reported.

## 17. Understand the output files

### Scoring

Strict QA scoring extracts an explicit answer without looking at the reference,
normalizes case/articles/punctuation/spacing, and checks exact equality against
all accepted reference aliases. Token F1 measures overlap and gives partial
credit for a close but differently worded answer. Both apply identically to
all methods. There is no last-number shortcut in the strict QA metric.

The older `correct`/`accuracy` fields use historical scoring, which can accept
substring containment and numeric/math extraction. They remain visible for
audit, but **use the alias-aware strict metric and F1 for the main compact QA
comparison**. Do not choose whichever scorer gives a preferred conclusion.

### Per-run JSON and trajectories

Per-run JSON contains `run_config`, `summary`, and `examples`. An example can
include the prediction, references, strict score/F1, legacy score, elapsed time,
error type/message, verification audit, and provider accounting. `rlm_subcalls`
is the enforced protocol's successful verification count; the separately named
`rlm_recorded_subcalls` comes from the vendor trajectory.

`selected_full_context` and `full_context_fallback` are different. The first
means the root selected the intact text; the second means the protocol had to
fall back after skipped/exhausted orchestration. Neither proves decomposition
helped. Inspect `selected_passages` when assessing evidence quality.

RLM trajectories are JSONL: each line is a recorded event/iteration, rather
than one large JSON array. `proxy_server.log` records server requests and
provider HTTP events. Metrics are saved after every example so interruption
does not discard previously completed work. Interrupted partial runs should
not be presented as a full evaluation.

### Usage and proxy counters

| Field | Meaning |
|---|---|
| `requests` | Proxy HTTP requests received, not all model calls |
| `upstream_calls` | Logical aggregation calls counted for successful requests |
| `failures` | Failed proxy requests |
| `physical_attempts` | Recorded upstream attempts, including retries |
| `logical_calls_including_failed` | Recorded logical calls including failed work |
| `reported_prompt_tokens` / `reported_completion_tokens` | Usage the provider actually reported to the proxy |
| `backend_calls` | Attempt counts by backend label and model, without keys |

The RLM usage entry for `...-via-aggregator` represents a proxy response, so its
call count is not the number of physical upstream aggregation attempts. Use
proxy telemetry to explain that multiplier. Root calls are outside proxy-only
counters. Some failed attempts do not report usage. Old RSA metrics contain
word-count estimates; current traces retain provider-reported attempt usage.
Do not treat either incomplete accounting or old estimates as exact billing.

## 18. Other experiments and utilities

These are separate from the main compact three-way comparison.

```powershell
python -m experiments.run_baseline_rsa --benchmark aime
python -m experiments.run_ablation
```

The ablation sweeps `ABLATION_POPULATION_SIZES` (default `2,4`) on AIME, using
the configured aggregation settings. Full compact profiles set the example cap
to zero, so these commands can run all 30 math questions; review the printed
request estimate before running them. Save them in separate result directories
if you want a clear separation from QA artifacts.

Analyze a saved RSA run's first candidate, ordinary majority vote, and final
aggregation without new model requests:

```powershell
python -m experiments.compare_aggregation results/metrics/compact_eval/baseline_rsa_long_context_2026-11-14_19-16-04.json --output results/metrics/compact_eval/rsa_candidate_comparison.json
```

That utility's original single-reference normalization is separate from the
main comparison's alias-aware QA scoring. It is a paired candidate diagnostic,
not a replacement for the main three-way report or a standalone service test.

`experiments.rescore_metrics` is an older tool that **rewrites the supplied
metrics file** using historical scoring. Use a copy if investigating it; do not
overwrite frozen evaluation evidence. Small `verify_*` scripts are manual API
smoke checks, not the main evaluation workflow. Avoid passing `--help` to the
RLM/combined runners as a dry run: those entrypoints start an experiment rather
than offering an argument parser.

## 19. Troubleshooting

| Problem | What to check |
|---|---|
| `No module named rlm` or an empty submodule folder | Run `git submodule update --init --recursive`, then `python -m pip install -e ./rlm`. |
| Python version failure | Activate `thesis-rlm` and check `python --version`; do not use an older system Python. |
| No API key configured | Create `.env`, set at least one real Groq key, and use `MODEL_PROVIDER=groq`. |
| Account check fails but a run succeeds | Checks test each account independently; the run may have used a healthy fallback. |
| Proxy connection refused | Start `python -m src.proxy_server` first and verify host/port/base URL match. |
| Port 8000 already in use | Stop the old proxy, or choose a free port and update `PROXY_PORT` and `PROXY_BASE_URL` together. |
| Proxy still uses old settings | Stop and restart it; it loads configuration at process startup. |
| HTTP 429 / long waits | Respect account limits; inspect retry/fallback logs. More keys in one organization may share quota. |
| HTTP 413 / `InputBudgetError` | Use the compact profile or smaller evidence; do not assume a paid plan accepts every input size. |
| HTTP 410 from NIM | The historical model was retired; the main profile disables that provider fallback. |
| `tool_use_failed` or empty content | These receive bounded retries; inspect the saved error if retries exhaust. |
| Unicode/cp1252 error | Use the current project verification adapter and Python environment; it avoids locale-based context files. |
| Comparison rejects files | Run all three methods on the same dataset/settings and pass the matching new files in the documented order. |
| Graphs show older scores | Supply the compact comparison explicitly; the no-argument plotting command uses the historical comparison. |
| Provider chart is absent | Supply the proxy log from the same run and check its timestamp coverage; other charts still work. |
| Freeze command says already frozen | Keep the existing record and use fresh result/log directories for a new study. |

## 20. Development history and remaining work

The project began as an API-only integration of RLM and RSA concepts. NVIDIA NIM
was the initial provider, then Groq became the main provider. The first
synthetic haystacks could be solved with Python alone, so a combined label did
not mean aggregation was used. Real-text haystacks exposed more realistic
errors, but large requests and weak orchestration still made comparisons hard
to interpret.

The earlier 11-item run scored 4/11, 5/11, and 3/11 under the historical scorer
for RLM, RSA, and combined. It is retained rather than relabeled. The current
work added enforceable evidence verification, same-model fallback, bounded
budgets/retries, Unicode support, better accounting, a compact disjoint split,
and PNG-only galleries. The new dataset differs, so an old-to-new accuracy jump
cannot be attributed solely to code fixes.

Completed checks include 81 offline regression tests, live independent Groq
account checks, development checks, and one frozen matched 12-item evaluation.
The project is a working thesis prototype, not a validated claim that combined
always wins.

Useful next studies are larger repeated evaluations, a verifier-prompt ablation
that isolates wrapper wording, harder multi-passage tasks within a measured
budget, and a separate study of actual long-context decomposition. Report
accuracy together with latency, requests, failures, and uncertainty. Keep model
sampling, data selection, and scoring consistent, and retain unfavorable runs.

## 21. References and data attribution

- [RLM upstream repository](https://github.com/alexzhang13/rlm): the pinned
  inference library used by the project; its license is in [rlm/LICENSE](rlm/LICENSE).
- [RSA upstream repository](https://github.com/HyperPotatoNeo/RSA): algorithm
  reference and optional math scoring helpers. This project reimplements the
  API-facing population loop rather than running its GPU evaluation scripts.
- [SQuAD official project](https://rajpurkar.github.io/SQuAD-explorer/) and
  [v1.1 development corpus](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json):
  Rajpurkar et al.'s question-answer data over Wikipedia passages, distributed
  under CC BY-SA 4.0. Preserve the source/QA attribution in the dataset files.
- [Groq rate-limit documentation](https://console.groq.com/docs/rate-limits)
  and [API error documentation](https://console.groq.com/docs/errors): consult
  these and your account's current settings when interpreting provider errors.

The detailed dataset and result reports remain in `data/` and `results/`.
Superseded root Markdown notes were consolidated into this README; their
original text is recoverable from Git history.
