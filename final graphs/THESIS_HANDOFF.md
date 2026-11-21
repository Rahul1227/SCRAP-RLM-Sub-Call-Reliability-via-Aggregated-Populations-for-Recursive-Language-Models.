# Thesis handoff: Phase I results and Phase II future work

Prepared on 21 November 2026 for the next thesis-writing session.

Working title: **SCRAP: Sub-Call Reliability via Aggregated Populations for Recursive Language Models**.

## 1. Agreed thesis scope

Present the current work as a Phase I prototype and feasibility study of
population-based verification inside an RLM. The primary evaluation is the
existing compact reading-comprehension experiment. Use figures **1–11** in this
folder for its main results, with figure **13** as exploratory multibench
evidence. Figure 12 was deliberately removed and must not be restored.

The primary finding is an observed compact-QA advantage with additional resource
use. It is not a claim of general, statistically established or guaranteed
Combined superiority. The eleven main figures describe the same twelve-question
experiment; they are not eleven independent experiments.

No new model requests were made to create these final figures. They are an
offline reanalysis of saved predictions and telemetry. The original dataset,
predictions, aliases and primary scores are unchanged. Later implementation
improvements must not be described as the implementation that generated these
historical compact results.

This handoff is the latest agreed experiment emphasis. Also read
[the existing authoring plan](<../Thesis Report/ReportPlan.md>) for the supplied
report format, first page, identity details, seminar material and writing style.
The older draft in `Thesis Report/SCRAP/` may require its results narrative and
figure selection to be revised to match this handoff. Do not assume it is the
approved final thesis.

## 2. Current primary dataset

`compact_eval` is the results directory name. The dataset is
[data/compact_qa_eval.json](../data/compact_qa_eval.json).

- **Source:** a project-specific subset derived from the official SQuAD v1.1
  development corpus, using real source text and official reference answers.
- **Main task:** reading comprehension and precise answer extraction from supplied
  text containing relevant evidence and distracting paragraphs.
- **Evaluation split:** 12 questions from 12 evaluation articles.
- **Development split:** three separate questions in
  [data/compact_qa_dev.json](../data/compact_qa_dev.json).
- **Context construction:** complete supporting source material mixed with
  distracting paragraphs from the same article, selected under deterministic
  construction rules. See the dataset guide for the exact selection procedure.
- **Maximum context:** 661 words and 4,168 UTF-8 bytes in this frozen evaluation.
- **References:** official accepted answer aliases are used only for scoring;
  generation receives the question and context.
- **Common inputs:** all three methods answer the same ordered twelve questions.
- **Primary scorer:** `qa-alias-exact-f1-v1`, strict alias-aware exact match and
  token F1. Preserve it when describing this saved experiment.
- **Dataset SHA-256:**
  `dfcb89431a9e219be8922b62ce6a8b7bc700aa6940d09e73c9af0784ff2a9cfd`.

Example: “What are Ctenophora commonly known as?” has the reference answer
“comb jellies.” This illustrates the reading-comprehension focus; it does not
represent a separate multi-hop or numerical-reasoning benchmark.

Dataset construction, source attribution and licensing are documented in
[data/compact_benchmark.md](../data/compact_benchmark.md) and
[data/compact_qa_manifest.json](../data/compact_qa_manifest.json).

## 3. Methods and historical settings

The saved compact experiment used Groq `openai/gpt-oss-120b` with low reasoning
effort and a 1,000-token maximum completion allowance.

| Method | Execution route | Successful upstream logical calls per item |
|---|---|---:|
| RLM | One RLM root and one direct verifier | 2 |
| RSA | Three candidates and one synthesis | 4 |
| Combined | One RLM root and one verifier expanded through the aggregation proxy | 5 |

The historical compact configuration recorded population 3, aggregation group
size 2, one aggregation round, one synthesis output, aggregation temperature
0.7, aggregation seed 7, and consensus-guard threshold 2. The RLM root used
temperature 0.0, maximum **4 iterations**, depth 2, and one concurrent sub-call.
Cross-provider fallback was disabled. The input character limit was 16,000 and
the verification evidence limit was 8,000 characters.

Both RLM methods used the same evidence-verification protocol. All twelve
recorded roots in each RLM condition selected full-context verification, without
automatic fallback. Consequently, this study does not demonstrate a benefit
from decomposing a document that exceeds the model/request context budget.

Use [recorded_parameters.csv](recorded_parameters.csv) and the original
[method manifest](../results/metrics/compact_eval/method_manifest.json) for the
complete recorded configuration. The historical aggregation implementation was
`evidence-consensus-v2`. The later `evidence-consensus-v3` code and its six-iteration
challenge profile are separate experiments and must not be backfilled into this
compact experiment's methodology.

## 4. Primary measured results

| Method | Strict exact match | Mean token F1 | Mean item time | Successful logical LLM calls | Recorded tokens |
|---|---:|---:|---:|---:|---:|
| RLM | 9/12 (75.0%) | 88.15% | 11.76 s | 24 | 17,497 |
| RSA | 9/12 (75.0%) | 87.22% | 21.31 s | 48 | 41,965 |
| Combined | **11/12 (91.7%)** | **98.68%** | 31.08 s | 60 | 51,529 |

All three methods recorded zero execution failures in this compact evaluation.
Combined gained two strict matches and lost none against each baseline: a
16.7 percentage-point difference in this saved run. The two-sided exact paired
p-value is **0.5** against each baseline. The sample does not establish
statistical or general superiority.

The gain required more computation. Combined used approximately 2.95 times the
recorded tokens and 2.64 times the mean item wall time of RLM. Discuss answer
quality together with that overhead. Wall time includes pacing, retries and
provider waits; it is not a measurement of pure provider inference speed.

Do not use the older permissive `summary.accuracy` field as the primary metric:
its legacy scorer differs from the frozen strict QA comparison. The strict
primary figures above are reproduced and checked against the original
[three-way comparison](../results/metrics/compact_eval/three_way_comparison.json).

### Token-based cost scenario

The figures reuse the explicit historical scenario of **USD 0.15 per million
input tokens** and **USD 0.60 per million output tokens**, retained in the saved
17 November analysis. These are arithmetic estimates from recorded tokens,
not invoices or a current-price claim.

| Method | Estimated recorded-token cost | Estimated cost per correct answer |
|---|---:|---:|
| RLM | USD 0.003066 | USD 0.000341 |
| RSA | USD 0.007070 | USD 0.000786 |
| Combined | USD 0.008957 | USD 0.000814 |

Formula: `(input tokens × input rate + output tokens × output rate) / 1,000,000`.
Some failed-attempt usage and direct retries were not retained historically.
Do not fabricate those measurements or describe retained usage as complete
account billing. Combined's proxy tokens are counted once. Its twelve proxy
requests expand to 48 upstream aggregation calls, giving 60 calls including
the twelve roots.

The user decided to leave cross-run estimation of missing historical telemetry
aside. No projected retry counts, token allocations or benchmark accuracy have
been added. Keep the distinction between recorded telemetry and the explicit
token-price calculation when writing captions.

## 5. Final figure map

| Figure | File | Intended thesis role |
|---|---|---|
| 1 | [01_quality_and_resources.png](01_quality_and_resources.png) | Compact QA overview: exact match, F1, calls and token-based cost |
| 2 | [02_token_composition.png](02_token_composition.png) | Recorded input/output token totals |
| 3 | [03_llm_call_breakdown.png](03_llm_call_breakdown.png) | Root, direct verifier and aggregation call accounting |
| 4 | [04_attempts_and_retries.png](04_attempts_and_retries.png) | Recorded attempts and retry coverage; preserve lower-bound labels |
| 5 | [05_latency_distribution.png](05_latency_distribution.png) | Mean, median, p95 and individual item wall times |
| 6 | [06_estimated_cost.png](06_estimated_cost.png) | Explicit token-price scenario and cost per correct answer |
| 7 | [07_resources_per_correct.png](07_resources_per_correct.png) | Tokens, time and logical calls per correct answer |
| 8 | [08_paired_outcomes.png](08_paired_outcomes.png) | Combined wins, losses and ties on matched questions |
| 9 | [09_item_correctness.png](09_item_correctness.png) | All twelve answer outcomes for each method |
| 10 | [10_item_latency.png](10_item_latency.png) | Per-question latency comparison |
| 11 | [11_quality_resource_tradeoff.png](11_quality_resource_tradeoff.png) | Observed answer-quality/resource tradeoff |
| 13 | [13_recorded_multibench_accuracy.png](13_recorded_multibench_accuracy.png) | Secondary exploratory five-family results from both recorded runs |

There is intentionally no figure 12. Its telemetry-coverage image was removed
at the user's request. The source data and resource-accounting explanations
remain available in the report and exports.

Preserve actual dates, task counts, metric names, cost assumptions and caption
qualifications. Figure 1's title has been corrected to “Compact QA: answer
quality and computational cost” with “12 evaluation questions per method.”

The PNGs are the final agreed results set. Other historical charts and report
illustrations remain in their original repository folders for provenance;
they are not replacements for the figure map above.

## 6. Current exploratory multibench evidence

Figure 13 uses actual completed experiments, not extrapolated compact-QA
scores. The five families are single-needle retrieval, multi-needle retrieval,
variable tracking, filtered aggregation and natural-text QA. Each recorded run
has six questions per family, thirty total.

| Recorded run | RLM | RSA | Combined |
|---|---:|---:|---:|
| 15 November 2026, `matched_v1` | 28/30 | 26/30 | **29/30** |
| 17 November 2026, `single_eval_2026-11-17` | **29/30** | 27/30 | 28/30 |

Both runs reuse the same frozen thirty questions. They are not sixty independent
evaluation questions. Combined leads the first run, but the second changes the
ranking. Do not select only the favourable run or claim a consistent clear win
across benchmarks. These small, compact task adaptations are not official
full-scale long-context benchmark scores.

Use [multibench_family_results.csv](multibench_family_results.csv) for all family
counts. Existing detailed evidence remains under
`results/graphs/multibench_eval/matched_v1/` and
`results/graphs/multibench_eval/single_eval_2026-11-17/`.

### Additional exploratory challenge completed in this session

The later synthetic challenge is a separate cohort and scoring policy. It is
not part of the primary compact result or figure 13. It has ten development
questions and thirty evaluation questions across temporal updates, multi-hop
joins, conditional aggregation, source precedence and ordered constraints.

- Completed development: 10/10 for all three methods.
- Completed evaluation: RLM **28/30**, RSA **29/30**, Combined **28/30**, using
  the prospectively frozen `task-specific-exact-v1` scorer.
- Evaluation manifest:
  `results/metrics/challenge_eval/challenge_improved_2026-11-21_eval/run_manifest.json`.
- Error review: `results/ChallengeErrorAnalysis-2026-11-21.md`. It was written
  before RSA finished; the complete manifest is authoritative for final RSA
  coverage. Two shared conditional-aggregation errors were checked against the
  visible source records and their references were retained.

Retain these completed outcomes as exploratory context or appendix evidence;
do not pool their scores with compact QA or silently discard them. Their
completion does not require a new inference campaign for thesis writing.

## 7. Explain the Phase I constraints accurately

State that the compact primary study was chosen to manage free-tier request
budgets, token/rate quotas, available experimental resources and execution
reliability. Distinguish the project's conservative request/evidence limits
from the model's advertised maximum context window.

Do not say that free-tier Groq could run only reading comprehension: compact
experiments on the other task families were also completed. Longer-context
tests and stronger generalisation claims remain future work.

## 8. Phase II future-work plan

The objective is to **test whether and under what conditions the observed
compact-QA advantage generalises**, rather than to guarantee a favourable
ranking.

1. Obtain a funded API budget and suitable request/context capacity. A chat
   product subscription and API access are distinct purchasing arrangements;
   plan specifically for the inference resources required by the experiments.
2. Evaluate longer documents and more diverse task families, including
   multi-evidence retrieval, multi-hop questions, tracking and aggregation.
   Use appropriately attributed benchmark instances and independent held-out
   questions. Do not reuse already-inspected cases as a fresh untouched holdout.
3. Freeze datasets, scoring, prompts, source versions, model settings and
   resource limits before evaluation. Apply the same questions and base model
   to all methods within each comparison.
4. Add repeated runs and balanced method orders to measure stochastic and
   provider-order variation. Preserve failures and every planned item.
5. Include equal-compute controls and mechanism ablations to distinguish the
   aggregation mechanism from the benefit of additional calls or tokens.
6. Retain full logical calls, physical attempts, retry histories, reported
   input/output tokens and item wall time, including failed work where the
   provider exposes usage. Record pricing assumptions separately from actual
   billed charges.
7. Report accuracy, uncertainty, paired comparisons and quality/resource
   tradeoffs, including conditions where Combined ties or loses.
8. Evaluate actual evidence selection and decomposition on longer contexts,
   rather than assuming that successful full-context verification establishes
   recursive long-context reasoning.

Paid access increases experimental capacity. Switching to a stronger model
also changes the experimental condition, so rerun every baseline under that
same model and avoid attributing a cross-model improvement solely to Combined.

### Suggested thesis-ready future-work paragraph

> Phase II will investigate whether the observed compact-QA advantage
> generalises to longer contexts and more diverse task families. Subject to
> available funding, paid API access will support larger request budgets and
> more extensive evaluation. I will compare all methods on shared,
> independently held-out tasks, with repeated measurements of answer quality,
> model calls, token consumption, latency and estimated cost. This evaluation
> will examine the conditions under which population-based verification
> improves reliability and whether its gains justify the additional
> computational expense.

## 9. Suggested report structure and claims

1. **Introduction:** research question, motivation for sub-call verification,
   and the Phase I scope and operational constraints.
2. **Background and related work:** RLMs, population aggregation, reading
   comprehension and evaluation of reliability/resource tradeoffs.
3. **Methodology:** the actual historical prototype and frozen compact
   experiment, dataset construction, reference separation and primary scoring.
4. **Results and discussion:** figures 1–11, paired outcomes, resource overhead,
   failure accounting, and figure 13 as secondary exploratory evidence.
5. **Conclusion and future work:** the supported compact finding, explicit
   limitations and the Phase II plan.

Suggested primary finding:

> In the twelve-question compact reading-comprehension evaluation, the combined
> method achieved eleven strict exact matches, compared with nine for each
> baseline. This observed improvement required more model calls, recorded
> tokens and execution time. The result provides preliminary evidence of a
> possible answer-reliability benefit under the tested conditions, while the
> small sample and exploratory multibench results limit broader conclusions.

Use simple language and first-person singular for the author's own work, as
specified in the authoring plan. Keep completed results in Results/Discussion
and proposed experiments in Future Work. Do not promise that Phase II will
prove Combined superior.

## 10. Files for the next session and reproducibility

Start with this handoff, then:

- [index.html](index.html): visual gallery of the final selected figures.
- [report.md](report.md): expanded compact resource report and graph captions.
- [method_summary.csv](method_summary.csv): method totals.
- [per_item.csv](per_item.csv): all 36 compact method/question outcomes.
- [recorded_parameters.csv](recorded_parameters.csv): historical public settings.
- [multibench_family_results.csv](multibench_family_results.csv): both recorded
  multibench runs, all five families and methods.
- [summary.json](summary.json): analysis metadata and source fingerprints.
- [validation.json](validation.json): checks that the primary results and
  input files remained unchanged and proxy usage was counted once.
- [build_report.py](build_report.py): offline reproduction script.
- [final_graphs.zip](final_graphs.zip): portable package including these figures,
  exports, report and handoff.

From the repository root, rebuild the analysis without model calls:

```powershell
python "final graphs/build_report.py"
```

The original compact metrics are under `results/metrics/compact_eval/`, and
the original source logs are under `results/logs/compact_eval/`. Their saved
results are the authority for historical predictions. Do not initiate new
model requests merely to write or format the thesis.

The final figure package was moved from
`results/graphs/compact_eval_extended_2026-11-21/` into this root-level folder.
Older conversation links may therefore point to the former location. Use the
paths in this handoff for the next session.
