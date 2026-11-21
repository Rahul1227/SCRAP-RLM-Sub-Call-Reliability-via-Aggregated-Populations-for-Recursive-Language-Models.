# Thesis Report Plan and Authoring Instructions

**21 November 2026 scope update:** use
[final graphs/THESIS_HANDOFF.md](<../final graphs/THESIS_HANDOFF.md>) for the latest
agreed Phase I thesis framing, primary compact-QA results, figure selection,
exploratory multibench evidence and future work. The earlier plan below remains
useful for author identity, report formatting and source material; its older
experiment emphasis does not override the newer handoff or user instructions.

Prepared on 20 November 2026. This is the handoff plan for writing Rahul Yadav's individual M.Tech. dissertation report. It is not the report itself.

All repository paths below are relative to the project root unless stated otherwise. This plan reflects the supplied seminar source, the supplied thesis sample, and the saved project evidence available on this date. Before writing, check whether newer evidence or user instructions have been added.

## 1. What the next author must produce

Write a clear account of the question I investigated, the system I built, how I tested it, what happened, and what I learned. Use very simple, normal English and first-person singular for my own work. Follow the sample's first page and five-chapter structure.

Working title, taken from `README.md`:

**SCRAP: Sub-Call Reliability via Aggregated Populations for Recursive Language Models**

Use this title unless I supply a revised title. The word reliability in the title describes the research question. It does not mean that the system provides a formal reliability guarantee.

The report should explain an implemented prototype and its measured limits. A positive result is not a requirement for a sound thesis. The latest experiment does not show a consistent accuracy advantage for the combined method.

The current deliverable is only this plan. When asked to prepare the report, the next author should create an editable report, using the supplied DOCX as the layout basis. A sensible filename is `Thesis Report/25535037_Report.docx`. Keep the sample unchanged. Export a matching PDF if requested or needed for submission, and verify that it matches the final editable report. Do not create unrelated deliverables or start another inference campaign as part of writing.

## 2. Instructions and evidence take priority in this order

1. My explicit instructions, including later corrections.
2. The supplied thesis sample for the first page and its stated report structure.
3. Frozen run manifests, dataset snapshots, predictions, and strict analysis for experimental facts.
4. Actual implementation and dated validation records for system behaviour.
5. The seminar source for continuity, identity details, and examples of my earlier writing.
6. General academic formatting conventions where the supplied material leaves a choice open.

Do not use a generic thesis template in place of the supplied sample. Do not use an old README default when a run manifest records a different setting. Do not turn a proposal into a completed result.

## 3. What I did in the seminar

### 3.1 Scope and main idea

I reviewed `seminar Report/main.tex`, a 1,356-line LaTeX source titled **Recursive Language Models: Scaling Inference Beyond the Context Window**. The seminar was a literature survey. It explained long-input difficulties, the history of recursive computation, and three inference frameworks: Recursive Language Models (RLM), Self-Reflective Program Search (SRLM), and Recursive Self-Aggregation (RSA).

The seminar described results from other authors' papers. It did not contain my own implementation or experimental evaluation. Its section titled **Synthesis: Comparing the Three Frameworks**, around source lines 1088–1095, proposed using RSA to improve RLM sub-call answers. It treated that composition as a question requiring experiments.

This gives the thesis a direct starting point:

> In my seminar, I reviewed RLM and RSA and considered using population aggregation within RLM sub-calls. In this thesis, I implemented this approach and compared it with two baselines.

This is a model of the intended voice, not text that must be copied verbatim. Do not claim that the combination is globally new without a separate, current literature check.

### 3.2 Seminar structure

The seminar uses this sequence:

- Title page; Candidate's Declaration; Acknowledgement; Abstract; Table of Contents; combined List of Tables and Figures.
- Introduction: the context-window problem, a historical parallel, and the report's scope.
- Conceptual Lineage: recurrent networks, gradients and gating, recursive tree networks, and the link to inference.
- Prior Approaches and Their Limits: context rot and existing approaches.
- Recursive Language Models: core idea, REPL algorithm, design principles, trajectories, and native training.
- Self-Reflective Program Search: uncertainty signals, selection, and published results.
- Recursive Self-Aggregation: population reasoning, algorithm, aggregation-aware training, and published results.
- Synthesis: comparison and possible composition of the methods.
- Unified Experimental Comparison: results assembled from the surveyed papers.
- Limitations and Open Problems; Conclusion; References.

Keep the progression from problem to method to evidence. Shorten the historical background. The thesis must give most of its space to my implementation, experimental protocol, results, and limitations.

### 3.3 Tone to keep and tone to change

Keep explanations before equations, concrete examples, definitions near their first use, and discussion of what a result means. The acknowledgement and declaration already use a direct personal voice.

The seminar body is more formal and rhetorical than the requested thesis style. Simplify phrases such as “The central move” to “The main idea.” Replace slogans such as “depth without commitment” with a direct description of how candidate answers are updated. Avoid repeated rhetorical questions, dramatic claims, and unnecessary comparisons.

The seminar uses 12-point text, one-inch margins, one-and-a-half body spacing, single-spaced title text, Roman front matter, and Arabic body numbering. These are useful body-format references, but they do not override the thesis sample.

### 3.4 Missing seminar material and errors not to carry forward

The supplied seminar folder contains only `main.tex`. Its `references.bib`, `iitr_logo.png`, 14 content figure files, and compiled PDF are absent. There are 15 image inclusions including the logo, 31 distinct citation keys, nine displayed equation environments, two algorithms, and five tables. These counts describe source content, not a verified rendered seminar.

Do not invent missing bibliography records or reuse unavailable figures. The thesis sample contains a usable institutional logo, so the missing seminar logo does not prevent preparing the cover.

Important corrections for the thesis:

- The seminar's cross-paper results table combines different experimental settings. It is not my controlled comparison. Do not calculate a method advantage by subtracting unmatched paper results.
- Avoid universal statements that a flat attention pass cannot solve a class of tasks. State the specific observed limitation under its tested settings.
- Do not say that source text never enters an RLM model call. A controller can print passages and pass selected or full text to a verifier.
- Derive aggregation call counts from this implementation. Do not copy the seminar's informal `N × T` description.
- Do not claim universal cost savings, secure isolation, native training, or successful long-context decomposition from the seminar discussion.
- Do not copy oversized images, forced placement of every float, or tables wider than the page.

## 4. Identity and submission facts

| Field | Value or instruction | Source/status |
|---|---|---|
| Student | Rahul Yadav | Seminar source |
| Enrolment | 25535037 | Seminar source |
| Supervisor | Prof. Durga Toshniwal | Seminar source; use unless corrected |
| Department | Department of Computer Science and Engineering | Both supplied sources |
| Institution | Indian Institute of Technology Roorkee | Both supplied sources |
| Degree | M.Tech. in Computer Science and Engineering | Seminar source |
| Submission line | CSC-701A: MTech Dissertation – Stage I | Thesis sample; preserve |
| Academic year | 2026 - 2027 | Thesis sample; preserve |
| Thesis title | SCRAP title in Section 1 | Working title from repository |
| Submission month/date | Not supplied | Do not reuse May 2026 automatically |
| Thesis work period | Not supplied | Do not invent dates for a declaration |
| Signatures/certificates | No completed signature or required certificate supplied | Never fabricate a signature or approval |
| Page/word limit | Not supplied | Use the provisional budget below; adapt if a requirement is supplied |

These unresolved administrative details do not block drafting the technical chapters. Record them in authoring notes. Only ask for them when needed to complete a submission-ready version. Do not leave unresolved markers in the final submitted document.

## 5. First page: match the supplied sample

### 5.1 Reference and observed layout

The authoritative file is `Thesis Report/Enrollment_No_Report.docx`. Its two pages were rendered and visually inspected during planning. Page 1 is the cover; page 2 gives report-structure instructions. The source DOCX was also inspected for page settings, text formatting, the embedded logo, section breaks, and footers.

The rendering wrapper returned a nonzero exit code after writing both page images. Both images existed and were opened successfully. This planning review establishes the observed sample layout; it does not replace a successful render-and-review cycle for the future final report.

The first page has black, centred text on white, a large gap between major blocks, an IIT Roorkee logo below the supervisor, and institution details beneath the logo. There are no decorative bands, coloured headings, or sidebar elements. The rendered sample shows a centred **1** at the bottom. The DOCX's first-page footer contains that literal number; do not silently suppress it because a generic thesis convention suggests an unnumbered cover.

### 5.2 Exact order and wording

Preserve the following block order and the sample's wording. Replace only the project title, student placeholder, and supervisor placeholder with the known details.

```text
[PROJECT TITLE IN CAPITALS]

A REPORT on the MTECH DISSERTATION
Submitted by
Rahul Yadav (25535037)

for the fulfillment
of
CSC-701A: MTech Dissertation – Stage I

Under the guidance of
Prof. Durga Toshniwal

[THE SAME IIT ROORKEE LOGO]

DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING
INDIAN INSTITUTE OF TECHNOLOGY ROORKEE
ROORKEE-247667
2026 - 2027
```

This text block describes sequence, not exact vertical spacing. Copy the original paragraph formatting, spacing, inline image, and cover section properties rather than reconstructing the page from this block alone. The title is long; fit it into balanced lines within the title area, then inspect whether later blocks still align with the sample. Do not squeeze the institution block onto another page or reduce all cover text to fit.

### 5.3 Measured cover settings

| Item | Setting from sample |
|---|---|
| Page | A4 portrait; OOXML width 11906 and height 16838 twips |
| Cover margins | Top 0.5 inch; left/right/bottom 1 inch |
| Following section margins | 1 inch on every side |
| Main typeface | Times New Roman; document default 12 pt |
| Project title | 18 pt bold; centred |
| Submission wording and short connecting lines | Italic where the sample uses italic; generally inherit 12 pt |
| Student and supervisor | 14 pt bold; centred |
| Course/stage line | 15 pt bold; centred |
| Department, institution, location, year | Visible runs are 14 pt bold; centred |
| Logo | Embedded `word/media/image1.jpeg`, linked through `rId8` |
| Logo dimensions | 1725295 × 1732915 EMU, about 1.887 × 1.895 inches; preserve aspect ratio |
| Cover footer | Preserve the supplied first-page footer and its observed number |

Some sample paragraphs inherit different spacing and contain intentional empty paragraphs. Preserve them in a cover copy; do not globally apply body styles to the cover. The exact appearance of a long replacement title must be checked visually.

### 5.4 Cover acceptance checks

- All cover material fits on one page, with the same visual hierarchy and block order.
- Name, enrolment, supervisor, stage, year, and institution are correct.
- The same logo is used at its original proportions.
- The report title has clean line breaks and does not overlap later blocks.
- The bottom institution block and footer remain inside the page.
- The sample's instruction page is removed from the finished report and replaced with real content.
- The sample itself remains unchanged.

## 6. Writing rules: very simple English and one author

### 6.1 Voice and ownership

Use **I** and **my** for actions I performed: “I implemented the proxy,” “I selected the evaluation questions,” and “I compared the saved answers.” Do not use “we,” “our,” or “us” for my individual project.

Use the method name for automatic behaviour: “RSA generated three candidate answers.” Use the original authors' names for their work: “Zhang et al. introduced RLM.” Do not mechanically replace a paper's “we” with “I,” as that would change ownership of the work.

Credit the upstream RLM library, the RSA research and reference repository, the SQuAD data, and the libraries used. Explain that I wrote the API-facing integration and evaluation tools. Do not imply that I invented RLM, RSA, or the base model.

### 6.2 Sentence and paragraph guidance

- Prefer common words: use, build, test, show, compare, change, help, and result.
- Prefer one main idea per sentence. As an editing guide, aim for many sentences around 12–22 words; do not force every sentence into a fixed length.
- Use connected paragraphs, usually three to six sentences. A paragraph should explain one point and why it matters.
- Define a technical term before relying on it. Give a small example if the definition is still abstract.
- Use past tense for completed actions, present tense for definitions and system behaviour, and future tense for planned work.
- Keep technical precision. Simple English does not mean vague explanations or omitted experimental details.
- Avoid beginning every paragraph with “I.” Mix my actions with clear statements about the system, data, and results.
- Avoid repeating the same result in several forms without adding an explanation.
- Use lists for steps and parallel facts; keep most chapter discussion in prose.
- Explain equations in words, define every symbol, and include only equations needed by the thesis.

### 6.3 Words and habits to avoid

Avoid “delve,” “leverage,” “groundbreaking,” “revolutionary,” “seamless,” “robust” without a defined test, “state of the art” without evidence, and “significant” when only a numerical difference is meant. Avoid long opening passages about the rapid growth of AI, repeated “Furthermore/Moreover” transitions, dramatic questions, and stock chapter summaries.

Do not add deliberate grammar mistakes, fake personal stories, invented struggles, or statements about passing AI detectors. Natural writing should come from accurate details, clear explanations, and honest reflection on my actual work. Do not invent why I made a choice when the record only shows what I chose.

### 6.4 Before-and-after examples

| Avoid | Prefer |
|---|---|
| We leveraged a sophisticated aggregation paradigm. | I used several candidate answers and one synthesis step. |
| Our framework robustly eliminates hallucinations. | I tested whether aggregation improved answer correctness. |
| It can clearly be observed that the proposed model is superior. | The combined method answered 28 of 30 questions correctly in this run. |
| The results were insignificant, so the methods are equal. | The paired tests did not establish a difference on this small evaluation. |
| RSA was more expensive in general. | RSA used more recorded tokens than RLM in this run. |
| The system recursively decomposed every long document. | The RLM controller selected the full context on all 30 evaluation items. |

Example of the desired results voice:

> I expected aggregation to reduce errors in the verifier's answer. The latest run did not show this improvement over RLM. RLM answered 29 of 30 questions correctly, while the combined method answered 28. One combined answer failed because of comma spacing. A separate diagnostic accepted that answer, but I kept the original score as the primary result.

Only describe an expectation as personal if it follows the recorded research question; do not invent additional motivations or experiences.

## 7. Research question, scope, and defensible contribution

Main question:

> Does population aggregation improve the correctness of an RLM evidence-verification answer, and what extra resources does it use?

Supporting questions:

| Question | Evidence needed | Present limit |
|---|---|---|
| RQ1: How do RLM, RSA, and Combined compare on answer correctness? | Frozen strict exact match, F1, paired item outcomes | Small suite; one latest run per method |
| RQ2: How much time, token use, and model work does each route require? | Item wall time, reported tokens, logical calls, physical attempts, retries | Pacing affects time; some failed usage is unknown |
| RQ3: Which errors and scoring choices affect interpretation? | Saved predictions, list diagnostic, selected cases | Diagnostic is post hoc; not a replacement primary metric |
| RQ4: What remains untested about the proposed mechanism? | Full-context audits, missing equal-budget controls, protocol review | No demonstrated decomposition or isolated causal gain |

Describe the contribution as:

1. An API-based integration that sends RLM verification through a population aggregation service.
2. A common experimental verification interface for the two RLM routes.
3. A frozen compact evaluation suite, matched predictions, and reproducible analysis.
4. Measurements of correctness, failures, wall time, recorded usage, and request counts.
5. An examination of output formatting, uncertain gains, and limits of the current experiment.

No model training or fine-tuning was performed for this contribution. SRLM, native RLM training, and aggregation-aware reinforcement learning belong in related work, not my implementation claims.

## 8. Actual system that the methodology must describe

### 8.1 Three execution routes

| Route | Flow | Typical successful logical upstream calls per item |
|---|---|---:|
| RLM | Question + context → root controller/REPL → `verify(passage)` → one direct verifier answer | 1 root + 1 verifier = 2 |
| RSA | Question + context → three candidate generations → one synthesis → consensus selection | 4 |
| Combined | Question + context → root controller/REPL → `verify(passage)` → local proxy → three candidates + synthesis → answer | 1 root + 4 aggregation calls = 5 |

These are the successful default paths, not upper bounds on all execution. Retries and extra root iterations can add attempts. Do not count a proxy request as one physical model attempt when it causes four upstream logical calls.

### 8.2 Implementation facts and source map

| Component | Main source | Required explanation |
|---|---|---|
| Verification adapter | `src/verification_protocol.py` | `VerifiedRLM`, `VerifiedLocalREPL`, evidence checks, cached verifier result, audited fallback |
| Population aggregation | `src/aggregator.py` | Initial candidates, synthesis, answer normalization, majority guard |
| Proxy | `src/proxy_server.py` | OpenAI-compatible local route used by the combined verifier |
| Provider clients | `src/nim_client.py`, `src/rlm_client.py` | Provider access, retry/fallback behaviour, RLM adapter |
| Prompts/configuration | `src/prompts.py`, `src/config.py` | Task, short-answer wrapper, and frozen experimental settings |
| Accounting | `src/inference_accounting.py`, `src/efficiency.py` | Direct attempts, proxy replacement, reported usage, unknown values |
| Data construction | `src/multibench.py` and retrieval/reasoning/QA modules | Family construction, split rules, source evidence |
| Primary scoring | `src/qa_metrics.py`, `experiments/compare_runs.py` | Alias-aware strict QA match/F1 and failure handling |
| Prospective typed scoring | `src/task_scoring.py` | Implemented parser; not the historical primary live scorer |
| Persistence | `src/persistence.py` | Atomic checkpoint replacement |
| Evaluation runner | `experiments/run_multibench.py` | Dataset snapshot, manifest, matched execution, explicit output files |
| Analysis | `experiments/analyze_multibench.py`, `experiments/analyze_detailed.py` | Strict rescoring, paired outcomes, tables, resource analysis, PNG export |
| Repeated-run planner | `experiments/run_repeated.py` | Orchestration exists; planned campaign was not executed |

The verification protocol is `evidence-verified-rlm-v2`. Evidence must be a nonempty exact substring, or list of substrings, of the context. The evidence allowance is 8,000 characters. The verifier receives the original question and supplied evidence, with an instruction to answer briefly and use `UNKNOWN` if evidence is insufficient. Direct query routes are disabled in this evaluation adapter. A successful verification response is cached; a budget-checked full-context fallback is separately recorded.

Exact substring membership establishes source membership. It does not prove that the evidence is complete or that the answer is correct. The adapter is a controlled experimental interface, not a proven security boundary.

The aggregation method is `evidence-consensus-v2`. With the saved default, three candidates and one synthesis give four logical aggregation calls. The final single synthesis receives **all three candidates**, even though `K = 2`. The guard can preserve an initial strict majority with at least two votes if synthesis disagrees. It uses candidate answers, not gold labels. Correlated errors remain possible.

For this loop, explain the call formula as `N + outputs_per_round × T`, giving `3 + 1 × 1 = 4`. Check the code before extending that explanation to other settings.

Both RLM routes selected the full context on every item in the latest run. Each had zero fallback items. A root choosing full context and a protocol fallback are different events. Do not invent a multilevel decomposition trace for these experiments.

## 9. Frozen dataset and experimental settings

### 9.1 Data construction

Read `data/multibench.md`, `data/multibench_manifest.json`, and the exact latest run snapshot before writing. There are 15 development items and 30 evaluation items: three development and six evaluation items per family.

| Family | Task |
|---|---|
| Single needle | Retrieve one parcel seal identifier among similar records |
| Multiple needles | Retrieve three dispersed identifiers in the requested order |
| Variable tracking | Follow static variable equalities to a terminal tag |
| Filtered aggregation | Filter a 16-record table, then count records or sum units |
| Real-text QA | Answer a SQuAD question using complete source paragraphs with same-article distractors |

Seed: `20261115`. Evaluation crosses nominal 160/360-word settings with assigned 10/50/90% depth. Development uses nominal 240 words. The frozen contexts reach at most 2,304 UTF-8 bytes, within a 3,000-byte construction limit. Use recorded actual lengths when discussing individual items.

Synthetic identifier namespaces are separate between development and evaluation. Real-QA articles are disjoint between splits, and the construction excludes 26 article titles used in earlier project datasets. This reduces project-level overlap; it does not establish that a public dataset was absent from model training.

Describe these as **local compact adaptations inspired by benchmark task families and selections from SQuAD**. They are not official full NIAH, RULER, or SQuAD benchmark scores. Gold answers and support metadata are scoring fields; they are not intended task input.

Assigned depth is not exact measured evidence placement. Tracking difficulty changes with 2/3/4 variable-to-variable links, plus the terminal-tag assignment, and aggregation uses count/sum/count across the assigned depths. Placement and difficulty are confounded. Depth charts cannot establish a causal lost-in-the-middle effect.

### 9.2 Latest recorded settings

Authoritative manifest: `results/metrics/multibench_eval/single_eval_2026-11-17/run_manifest.json`.

| Setting | Recorded value |
|---|---|
| Provider/model | Groq `openai/gpt-oss-120b` |
| Reasoning effort | low |
| Maximum completion | 1,000 tokens |
| Root temperature | 0.0 in the shared RLM runner |
| Population / K / rounds / outputs per round | 3 / 2 / 1 / 1 |
| Candidate and synthesis temperature | 0.7 |
| Aggregation seed | 7; does not guarantee deterministic API responses |
| Consensus minimum | 2, with a strict initial majority required |
| RLM iterations / depth / concurrent subcalls | 6 / 2 / 1 |
| Client concurrency / minimum request interval | 1 / 8 seconds per client |
| Retry allowance | 3 |
| Cross-provider fallback | Disabled |
| Method order | RLM → RSA → Combined |
| Execution | 17 November 2026, 07:05:21–07:42:35 UTC |
| Dataset SHA-256 | `6f0640af324cc975494ccce6b89199aa92567623244515a849e03712ec65a811` |

The request bound uses message-content UTF-8 bytes, a 64-unit framing reserve per message, and reserved completion allowance, with a bound of 7,600. Describe it as a conservative operational bound, not exact tokenizer measurement. Do not silently truncate evidence to pass it.

Record execution-environment versions from the manifest, including Python 3.11.15. Do not present current machine versions or generic README defaults as the historical execution environment. Explain that hosted APIs removed the need for local GPU inference; do not invent hardware specifications.

## 10. Evidence and result ledger

### 10.1 Main result to use

Use `single_eval_2026-11-17` as the main current experiment because it is the latest completed saved run. This is one evaluation per method on the same fixed 30 items. There are 90 method-item records, not 90 independent questions.

Main result sources:

- `results/graphs/multibench_eval/single_eval_2026-11-17/analysis.md`
- `results/graphs/multibench_eval/single_eval_2026-11-17/detailed_analysis.md`
- `results/graphs/multibench_eval/single_eval_2026-11-17/summary.json`
- `results/graphs/multibench_eval/single_eval_2026-11-17/per_item.csv`
- `results/metrics/multibench_eval/single_eval_2026-11-17/run_manifest.json` and the files it names
- `results/SingleEvaluationValidation-2026-11-17.md`

| Method | Primary strict exact match | Mean token F1 | Execution failures |
|---|---:|---:|---:|
| RLM | 29/30, 96.7% | 98.9% | 0 |
| RSA | 27/30, 90.0% | 93.3% | 0 |
| Combined | 28/30, 93.3% | 95.6% | 0 |

Combined versus RLM: zero wins, one loss, 29 ties; difference −3.3 percentage points. Combined versus RSA: two wins, one loss, 27 ties; difference +3.3 percentage points. Both overall exact two-sided paired McNemar p-values and Holm-adjusted p-values are 1.0. Holm adjustment covers the saved family of 12 overall/family tests. These results do not establish general superiority or equivalence.

Wilson intervals in the saved analysis are descriptive and depend on an approximate independent-binomial interpretation. The fixed stratified suite and one inference per item limit that interpretation. They do not measure between-run variability.

**Critical scoring rule:** raw runner `summary.accuracy` uses a legacy scorer. It is not the strict result table above. In the latest raw files it can report 1.0 for RLM and RSA. Use generated strict analysis and its recorded predictions; never select a metric because it gives the preferred conclusion.

### 10.2 Family results and diagnostic

| Family, six items each | RLM | RSA | Combined |
|---|---:|---:|---:|
| Single needle | 6/6 | 6/6 | 6/6 |
| Multiple needles | 6/6 | 6/6 | 5/6 |
| Variable tracking | 6/6 | 6/6 | 6/6 |
| Filtered aggregation | 6/6 | 6/6 | 6/6 |
| Real-text QA | 5/6 | 3/6 | 5/6 |

The disclosed post-hoc ordered-list diagnostic changes Combined to 29/30 overall and 6/6 on multiple needles. It changes no RLM or RSA outcome. Keep this in a separate diagnostic table, with its reason and version. Do not replace the primary table or introduce new significance claims from that rescore. Token F1 does not validate list order.

### 10.3 Resources from the same latest run

| Method | Mean / median / p95 seconds per item | Input / output tokens | Logical calls / physical attempts / retries | Estimated USD |
|---|---:|---:|---:|---:|
| RLM | 6.88 / 9.03 / 12.30 | 31,687 / 2,970 | 60 / 79 / 19 | 0.00653505 |
| RSA | 33.72 / 31.95 / 39.46 | 61,161 / 6,698 | 120 / 124 / 4 | 0.01319295 |
| Combined | 33.37 / 32.01 / 32.24 | 81,652 / 7,963 | 150 / 153 / 3 | 0.01702560 |

Keep input and output tokens distinct. Their totals are 34,657, 67,859, and 89,615 respectively. The latest accounting retains available unsuccessful-attempt usage separately from successful trajectories. Some provider error responses omit usage; unknown is not zero.

Time is item wall time, including client pacing, provider waits, and retries. Unequal per-client pacing and fixed method order prevent a claim about pure model inference speed. Sums of item times exclude setup and between-item overhead. Do not confuse them with the whole manifest duration.

USD values are the saved uniform uncached rate scenario: $0.15 input and $0.60 output per million tokens, recorded as checked on 17 November. They are estimates, not invoices or actual account charges. They omit free allowances, cache discounts, and unreported usage. A present-day pricing claim requires a new check of official documentation; reproducing this historical scenario does not.

Explain accounting once: replace combined proxy requests with their upstream aggregation work; count proxy-reported tokens once. Logical calls are intended generations; physical attempts include retries. Do not combine proxy counters and root totals without checking what each already contains.

### 10.4 Earlier cohorts: report separately

| Saved cohort | Items | RLM | RSA | Combined | Primary source |
|---|---:|---:|---:|---:|---|
| Compact QA, 14 November | 12 | 9/12 | 9/12 | 11/12 | `results/CompactEvaluation-2026-11-14.md` |
| `matched_v1`, 15 November | 30 | 28/30 | 26/30 | 29/30 | `results/MultiBenchmarkEvaluation-2026-11-15.md` |
| `single_eval_2026-11-17` | 30 | 29/30 | 27/30 | 28/30 | Latest `analysis.md` |

The two 30-item runs use the same frozen suite. Do not pool them as 60 independent questions, call the latest dataset newly held out, or report only the older run because Combined ranked first. The 12-item cohort is a different dataset and is also separate. Its paired p-value was 0.5 against each baseline.

Earlier 11-item work, including an unfavourable combined result, is retained in `results/ThreeWayEvaluation-2026-11-14.md`. If discussing it, preserve its historical scoring label. A changed dataset, scorer, and implementation prevent attributing an old-to-new score change to code fixes alone.

## 11. Required report outline and provisional size

The sample explicitly asks for Acknowledgement, Abstract, Table of Content, five chapters, and References. Follow that structure. Do not expand it into separate numbered implementation, evaluation, discussion, and limitations chapters. Put those topics inside Chapters 3 and 4.

A provisional target is about 40–50 pages before optional appendices, including figures, references, and front matter. This is an authoring estimate, not an institutional limit. Write to the evidence, not to fill pages. Rough chapter prose budgets are given below; they are flexible.

### Front matter

1. Cover matching the sample, one page.
2. Acknowledgement, about half to one page. Use I/my. Thank only people and support actually confirmed; do not invent specific assistance.
3. Abstract, about 250–350 words, one page. State problem, my approach, three routes, 30-item setup, primary results, extra resources, and limits. Rewrite it for this thesis; do not reuse the seminar's published-paper statistics.
4. Table of Contents, automatically generated to two heading levels.
5. List of Figures and List of Tables, if the number of items makes them useful; an abbreviations list may follow.

The sample does not request a Candidate's Declaration or supervisor certificate. Add either only if an actual submission requirement is supplied. The seminar's declaration is not permission to invent a thesis work period or approval statement.

Keep the cover footer as supplied. For later front matter, Roman numbering and Arabic numbering restarted at Chapter 1 are a provisional convention drawn from the seminar, not a stated sample requirement. Use separate sections so changes do not affect the cover.

### Chapter 1: Introduction

Approximate target: 4–5 pages; 900–1,300 words.

1.1 Background: why answers based on supplied evidence can fail; distinguish context-window capacity from effective use of evidence.

1.2 Objective: test population aggregation within an RLM verifier and measure quality/resource tradeoffs.

1.3 Motivation: the seminar's proposed composition and the risk of relying on one sub-call answer. Keep the personal link brief and factual.

1.4 Problem Statement: define the comparison, the same-model constraint, and the meaning of correctness in this report.

1.5 Research Questions and Scope: use Section 7; explain compact tasks and what they cannot test.

1.6 Contributions and Report Organisation: distinguish my implementation from reused methods; give a short chapter map.

Exit check: a reader should understand what I tested without already knowing RLM or RSA. Do not state that the hypothesis was confirmed.

### Chapter 2: Literature Survey

Approximate target: 6–8 pages; 1,400–2,000 words.

2.1 Long-input difficulties and context rot; brief background only.

2.2 RLM: external context, controller, REPL, sub-calls; explain with a simple schematic and attribution.

2.3 RSA: candidate population, synthesis, possible benefits and correlated-error risks.

2.4 Related approaches: SRLM, self-consistency, self-refinement, retrieval/chunking where directly relevant. Keep RNN/LSTM history to a short paragraph or omit it if it does not support the question.

2.5 Related evaluation work: NIAH/RULER, SQuAD, answer formatting and quality/resource evaluation.

2.6 Research Gap: explain why the local comparison is useful and what the thesis evaluates. Avoid “no previous work exists” without a current search.

Required table: method, main mechanism, type of extra computation, limitation relevant to this thesis, and source. Clearly label paper results as reported by their authors; do not present an unmatched cross-paper leaderboard as a fair experiment.

Exit check: every external claim has a verified source, and the reader can see the link to my experiment.

### Chapter 3: Methodology/Experimental Setup

Approximate target: 11–14 pages; 2,600–3,500 words.

3.1 Study Design: three conditions, common model, matched questions, and research-question mapping.

3.2 Overall Architecture: show the three routes; distinguish controller, evidence verifier, proxy, aggregator, and provider.

3.3 Evidence Verification: selection rules, source membership, prompt wrapper, cached answer, fallback audit, and limits of the interface.

3.4 Population Aggregation: candidate generation, synthesis using all final candidates, majority guard, logical-call formula, and a small pseudocode listing matching the implementation.

3.5 Implementation: module responsibilities, upstream reuse, API-only execution, retries, request bounds, persistence, and usage recording. Explain purpose before naming files.

3.6 Dataset: five families, development/evaluation counts, construction, split separation, lengths/depths, gold generation, and leakage precautions.

3.7 Frozen Settings: latest manifest table, method order, version information, and reproducibility identifiers.

3.8 Metrics and Analysis: strict alias-aware exact match, token F1, failures in denominators, paired comparisons, adjusted tests, descriptive intervals, resources, and separately labelled diagnostic scoring.

3.9 Execution and Validation: one latest pass, 90 records, checkpointing, dated offline checks, and provenance. Separate code correctness tests from empirical evidence for the hypothesis.

Useful equations: exact-match average; token precision/recall/F1 with zero-case handling; aggregation call count; explicitly rated token-cost estimate. Verify each against code. Avoid unrelated neural-network equations used only to add technical appearance.

Exit check: another student could follow the setup from the report and repository without needing hidden conversation context. Do not include credentials or local personal paths in printed commands.

### Chapter 4: Results

Approximate target: 10–13 pages; 2,200–3,000 words.

4.1 Completion and Primary Overall Results: 30 items per method, all records retained, zero execution failures; lead with the strict latest table.

4.2 Paired Outcomes and Uncertainty: wins/losses/ties, exact tests, Holm correction, and small-sample limits. Say percentage points when describing accuracy differences.

4.3 Results by Task Family: six items per family and visible ceiling; avoid broad rankings based on one or two questions.

4.4 Output Formatting and Error Cases: ordered-list diagnostic, natural-QA answer precision, and effect of the scorer. Keep the primary result unchanged.

4.5 Time, Tokens, Calls, and Estimated Cost: include mean/median/p95 time, retry counts, usage, and the historical pricing scenario. Discuss quality together with resources.

4.6 Relation to Earlier Runs: a compact cohort ledger, changed rankings, same-suite reuse, and no pooling.

4.7 Discussion Against the Research Questions: state what the evidence supports and what remains unresolved. Treat better factual reasoning as unproven when the observed difference is output formatting.

4.8 Limitations and Threats to Validity: use Section 14. Describe the impact of each limit on a claim, not just a generic list.

Exit check: abstract, tables, figures, and conclusions agree. Every chart caption identifies its run, denominator, metric, and material caveat.

### Chapter 5: Conclusion and Future Work

Approximate target: 3–4 pages; 650–1,000 words.

5.1 Work Completed: briefly restate the question and implemented system in first person.

5.2 Conclusions: answer each research question using the latest evidence. State plainly that the combined method did not improve strict accuracy over RLM in the latest run and used more recorded tokens and calls. The diagnostic ties their quality; it does not establish a gain.

5.3 Future Work: harder held-out tasks, typed scoring frozen before inference, equal-budget controls, repeated method orders, improved accounting and isolation, and genuine long-document decomposition.

5.4 Closing Paragraph: a short statement of what I learned about the tested combination. Do not repeat every table or promise universal gains.

### References and appendices

Use one consistent academic citation style. The seminar used `natbib` and `plainnat`; an author-year style is a reasonable continuity choice because the sample does not specify a citation style. If an actual departmental rule is supplied, follow it instead.

References follow Chapter 5 and are not a sixth numbered chapter. Suggested optional appendices: A, public prompts and pseudocode; B, complete settings and reproduction instructions; C, supplementary figures and per-item results; D, implementation status and validation details. Keep bulky logs and raw JSON in the repository and reference their paths.

## 12. Figure and table plan

Use original simple diagrams for architecture and existing PNG plots for measured results. Do not use image generation for scientific charts or screenshots of tables. Recreate any necessary prior-work schematic with attribution, or use an original with an accurate caption.

All named latest plots below are in `results/graphs/multibench_eval/single_eval_2026-11-17/`.

| Proposed figure | Source or creation task | Placement/purpose |
|---|---|---|
| Three-route architecture | Draw from verified code | Chapter 3; explain where model calls multiply |
| One combined verification request | Draw a sequence diagram | Chapter 3; root, proxy, candidates, synthesis, returned answer |
| Dataset construction | Small original diagram/table | Chapter 3; splits and five families |
| Primary accuracy | `01_overall_accuracy.png` | Chapter 4; latest primary metric |
| Family results | `02_family_method_matrix.png` | Chapter 4; small denominators visible |
| Paired outcomes | `06_paired_outcomes.png` | Chapter 4; matches paired comparison table |
| List-format diagnostic | `08_posthoc_ordered_list_diagnostic.png` | Chapter 4; explicitly post hoc |
| Latency distribution | `11_latency_distribution.png` | Chapter 4; time includes pacing/retries |
| Token/cost composition | `12_token_and_cost_composition.png` | Chapter 4; historical estimate caveat |
| Calls and retries | `13_llm_invocations_and_retries.png` | Chapter 4; logical versus physical work |
| Quality/resources | `14_quality_resource_frontiers.png` or `15_resources_per_correct_answer.png` | Use the more readable and useful one; avoid repetition |
| Supplementary audit | `18_per_item_resource_audit.png` and other useful plots | Appendix |

Twenty PNG plots exist in the latest gallery, `index.md`. Do not place all 20 in the main body. Depth/length/difficulty plots (`03`, `04`, `17`, `20`) must disclose confounding and measured-versus-assigned placement. Dense dashboards may be better left in the appendix or omitted if unreadable at report size.

Minimum useful tables: literature comparison; route differences; dataset families; frozen settings; latest primary results; paired outcomes; family scores; resources; selected error cases; earlier cohort ledger; future-work status. Combine tables only when they remain readable. Do not repeat identical values in a table and chart without a clear reason.

Captions should say what is measured and why the figure is included. Keep consistent method names and colours. Use units on axes, legible labels, and counts beside percentages. Number figures/tables by chapter and refer to each in the surrounding text. Put table captions above and figure captions below unless a supplied rule says otherwise.

## 13. Error examples to inspect before writing

Use the latest `per_item.csv` and underlying prediction records. Quote exact short answers and item IDs, and distinguish factual errors from formatting failures.

| Item | Observed issue | Interpretation |
|---|---|---|
| `multi_needle_eval_w360_d90_r000` | Combined: `V702595,V513492,V518805`; reference: `V702595, V513492, V518805` | QA punctuation deletion joins adjacent identifiers; diagnostic accepts correct order |
| `real_qa_eval_w360_d50_r000` | All routes: `solar energy`; reference: `solar` | Strict span precision differs although the longer phrase has overlap |
| `real_qa_eval_w360_d10_r000` | RSA gives a production-company sentence rather than the short `BBC` span | Output precision problem; inspect exact extraction before quoting |
| `real_qa_eval_w360_d90_r000` | RSA gives an ownership sentence rather than `The Walt Disney Company` | Another short-answer/extraction issue; do not infer a lack of factual knowledge |

Do not claim that these examples prove better reasoning. Do not silently edit predictions to improve scores or make an error example more readable. Truncate long quoted output only with a clear ellipsis and without changing its meaning.

## 14. Required limitations and their implications

1. **Small fixed suite:** 30 items and six per family limit generalisation and statistical power.
2. **One latest inference per method/item:** no estimate of run-to-run stability; API seeds do not make responses deterministic.
3. **Task ceiling:** after the list diagnostic all synthetic items are correct, so the suite has little ability to separate stronger methods.
4. **Full-context verification:** both RLM routes selected intact context on all items; the study does not demonstrate benefits from decomposition or context-window extension.
5. **Public source data:** article-disjoint project splits do not exclude pretraining exposure to SQuAD.
6. **Placement/difficulty confounding:** depth plots cannot isolate a causal effect of evidence location.
7. **Unequal compute:** routes use different call/token budgets; the experiment cannot isolate aggregation from additional computation.
8. **Prompt differences:** standalone RSA uses a flat task while RLM routes use a verifier wrapper; Combined versus RSA is not a pure controller-only ablation.
9. **Time confounding:** fixed route order, separate client pacing, provider load, waits, and retries affect wall time.
10. **Incomplete billable usage:** provider-unreported failed usage remains unknown; cost estimates are not charges.
11. **Scorer suitability:** the historical QA scorer has an identifier-list formatting artifact; the disclosed diagnostic is exploratory.
12. **Protocol security:** `results/architecture_review/review.md` demonstrated possible protocol-state mutation by generated Python. Saved runs contain no reported evidence that this bypass was used, but the interface is not an adversarial isolation boundary.

The architecture review is a dated 15 November snapshot. Some issues were later improved: atomic writes, failure overrides, configuration validation, completion finish-reason checks, and direct attempt telemetry. Compare it with `results/ReliabilityValidation-2026-11-15.md` and the latest validation. Do not describe every original gap as still unchanged or claim that later ordinary tests prove secure isolation.

## 15. Completed work versus planned work

| Status | Work | How to write about it |
|---|---|---|
| Implemented and evaluated | Three routes, verifier interface, population loop, compact suite, saved comparisons | Past tense for my work; cite runs |
| Implemented supporting code | Atomic persistence, prospective typed parser, repeated-run planner, detailed accounting/analysis | Explain existence separately from live experimental use |
| Dated validation | `results/SingleEvaluationValidation-2026-11-17.md` records 184 passing offline tests and 20 PNG exports | State date and scope; do not claim a fresh test execution unless rerun |
| Exploratory diagnostic | Ordered-list historical rescore | Label post hoc and keep primary scores frozen |
| Proposed | Five-call equal-budget controls and mechanism ablations | Future work; not completed comparisons |
| Proposed | Six balanced-order repetitions on the existing suite | Planner/dry run exists; no completed six-run campaign |
| Proposed | New 300-item suite with independently crossed difficulty and placement | No results exist for this proposal |
| Proposed | Trusted worker isolation, parent-owned state, shared pacing, deadlines, durable complete ledgers | Engineering future work, with specific current limits |
| Proposed | Real long-document decomposition evaluation | Separate required experiment |

`docs/defense_protocol.md` is a prospective study design, not a report of completed tests. Its 30-item/six-repeat proposal needs at least 1,980 upstream calls; its 300-item/six-repeat default proposal needs at least 19,800. Do not launch these while preparing the report. Do not call existing historical data preregistered after outcomes were examined.

## 16. Citations, attribution, and fact checking

Use primary papers for technical claims, official repositories for implementation details, original dataset documentation for data, and official provider documentation for operational claims. Read the supporting passage, not just an abstract or a citation key. Browse when checking unprovided papers, uncertain claims, present-day implementation status, or current prices.

Starting points already present in the repository:

- `data/multibench_references.bib`: benchmark and operational references; verify the records and supporting claims.
- Seminar keys `zhang2026rlm`, `venkatraman2025rsa`, and `alizadeh2026srlm`: leads for the three core papers; the missing seminar bibliography means the keys alone are not complete references.
- Seminar keys `hong2025contextrot`, `hsieh2024ruler`, `bertsch2025oolong`, `chen2025browsecomp`, `bai2025longbench2`, and `kamoi2024selfcorrect`: optional leads only where relevant.
- `README.md`, References and Data Attribution: upstream RLM and RSA repository links, SQuAD project/source links, and official Groq documents.
- Pinned RLM/RSA source identities and code hashes from the experimental manifest; use version-specific implementation statements.

For every reference, verify title, authors, year, version, venue or preprint identifier, URL/DOI, and the passage supporting the claim. Do not fabricate missing metadata. Do not copy all 31 seminar citations if most do not support this thesis.

Attribute SQuAD's source passages and dataset licence as documented in the project (CC BY-SA 4.0). Preserve relevant source identifiers. Attribute adapted diagrams; check reuse rights before copying paper figures. Prefer paraphrase over long quotations.

Use normal citations inside the report. Do not expose chat tool reference IDs. Keep the source of my own results identifiable with run IDs, dataset hashes, manifest paths, and the repository revision. External citations support prior work; local artifacts support my experiments.

## 17. Body formatting and production rules

Use a restrained academic layout consistent with the cover and seminar. Unless a later rule says otherwise: A4 portrait, one-inch body margins, Times New Roman 12 pt, 1.5 body line spacing, and consistent paragraph spacing. The sample's normal paragraph styles use 8 pt after and 1.5 spacing; use that as a starting point. Keep the copied cover's formatting independent.

Use real heading styles and numbered subsections. Start each chapter on a new page. Keep headings with their next paragraph, captions with their figures/tables, and repeat table headers across pages. Let table rows expand; avoid fixed heights that clip text. Use readable table/figure text, preferably at least 10 pt at final size. If a plot is too dense, simplify or split it instead of shrinking it until unreadable.

Use real editable tables and equations where practical. Use chapter-based cross-references and update them after layout changes. Avoid manual TOC page numbers, pasted screenshots of prose, large empty gaps, and unrelated decorative visuals.

Read the available documents skill when producing DOCX. Its required production loop is render → inspect page images → fix → render again. Use `render_docx.py --renderer artifact-tool` with the supported bundled runtime. Inspect every final page, including cover, TOC, tables, and references. If the renderer fails, resolve or accurately report the problem; do not treat a file existing as proof of a clean report.

The planning-time sample images were temporary QA material and are not required source files. Regenerate them from the unchanged sample when comparing the future cover. Do not commit caches, secrets, or temporary render files as report content.

## 18. Suggested authoring workflow

1. Read this plan, any new user instructions, and applicable repository instructions. Confirm that the saved evidence has not changed.
2. Read the seminar's introduction, synthesis, and conclusion in context. Read the complete sample and regenerate its cover preview. Recheck the local sources listed in Sections 8–10.
3. Build an evidence ledger with columns: claim, chapter, source file, run/item ID, metric/version, value, caveat, and verification status. Resolve conflicting values before writing prose.
4. Create a report copy from the sample. Replace cover placeholders carefully. Insert the five-chapter skeleton and front matter; remove the instruction page.
5. Verify core bibliography records using primary sources. Create the thesis reference library and a short source note for each important literature claim.
6. Draft Chapter 3 first from the actual code and frozen setup. Prepare architecture diagrams, the settings table, and metric definitions.
7. Draft Chapter 4 from strict analysis and per-item evidence. Reconcile table/chart totals and keep diagnostics and earlier cohorts separate.
8. Draft Chapters 1, 2, and 5 around what was actually built and learned. Write the abstract last, after conclusions are stable.
9. Edit for simple English and individual voice. Replace vague claims with concrete actions, counts, settings, and limits. Read key passages aloud for natural flow.
10. Generate the editable document, update fields/cross-references, render it, inspect every page, and fix defects. Compare the first page with the sample, accounting for the longer title.
11. Run the factual and presentation checklist below. Resolve required administrative fields before calling the report submission-ready.
12. Deliver only the requested final report files and a short note about any remaining issue. Keep source, references, and assets organised for later edits.

Useful future source organisation, to create only when authoring starts:

```text
Thesis Report/
  Enrollment_No_Report.docx      # unchanged supplied sample
  ReportPlan.md                 # this handoff
  25535037_Report.docx           # final editable report
  references.bib                # verified thesis bibliography, if used
  assets/                       # extracted logo and original diagrams
  source/                       # report source and build script, if needed
```

Keep QA previews in temporary or clearly excluded working storage. Do not duplicate all result logs into the report folder. Reference existing immutable evidence instead.

## 19. Final acceptance checklist

### Content and ownership

- [ ] The report uses I/my for my work and credits external methods/data correctly.
- [ ] It follows the sample's five chapters and required front matter.
- [ ] It explains how the seminar proposal became the implemented comparison.
- [ ] The abstract describes my thesis experiment rather than other papers' scores.
- [ ] No fabricated personal experiences, hardware, dates, approvals, or citations appear.
- [ ] The English is simple, grammatical, direct, and specific.

### Evidence and claims

- [ ] Latest primary scores are RLM 29/30, RSA 27/30, Combined 28/30.
- [ ] Combined's 29/30 diagnostic is separate and explicitly post hoc.
- [ ] All 30 items per method stay in denominators, including failures.
- [ ] Legacy `summary.accuracy` is not mistaken for strict accuracy.
- [ ] Both latest overall paired p-values are 1.0, with their scope explained.
- [ ] Nonsignificance is not described as equivalence.
- [ ] Earlier cohorts are labelled separately and are not pooled as independent tasks.
- [ ] No claim of consistent superiority, secure isolation, or demonstrated decomposition appears.
- [ ] Resources reconcile, proxy tokens are counted once, unknown usage stays unknown, and pricing/time caveats remain visible.
- [ ] Full-context selection, small-sample limits, prompt/compute differences, and depth confounding are discussed.
- [ ] Implemented code, dated tests, exploratory analysis, and proposed experiments are clearly distinguished.
- [ ] Every reported value and figure can be traced to its exact saved source.

### Document and submission

- [ ] The first page matches the sample's layout, wording, logo, hierarchy, and footer treatment.
- [ ] The longer project title fits without moving later cover blocks off the page.
- [ ] Name, enrolment, supervisor, course/stage, and academic year are correct.
- [ ] Required unknown dates or other administrative details are resolved before submission.
- [ ] No sample instruction page, TODO, placeholder, broken citation, or missing asset remains.
- [ ] TOC, lists, captions, and cross-references match the final pagination.
- [ ] Every table and plot is legible at its final size.
- [ ] Every page of the final rendering has been inspected after the last layout change.
- [ ] The supplied sample and frozen experiment artifacts remain unchanged.

## 20. Ready-to-use handoff for the next author

> Prepare Rahul Yadav's individual M.Tech. dissertation report using this ReportPlan.md and the current repository evidence. Use very simple, normal English and I/my for Rahul's own actions. Follow Enrollment_No_Report.docx for the first page, preserving its wording, block order, logo, typography, spacing, and footer treatment. Use its five chapters: Introduction; Literature Survey; Methodology/Experimental Setup; Results; Conclusion and Future Work. The seminar was a literature survey that proposed using RSA within RLM sub-calls. The thesis implemented and tested that idea. The latest primary result is RLM 29/30, RSA 27/30, and Combined 28/30; the separately labelled ordered-list diagnostic changes Combined to 29/30. Do not claim general superiority or long-context decomposition. Use frozen strict analysis and manifests, not legacy accuracy fields. Report time, tokens, calls, retries, uncertainty, error cases, and limitations together. Keep older cohorts and proposed experiments separate. Verify literature against primary sources, resolve submission details without inventing them, and render and inspect the finished document before delivery. Do not run new inference merely to write the report.
