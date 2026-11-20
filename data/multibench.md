# Compact multi-benchmark data and evaluation protocol

This suite broadens the thesis comparison across five task families while keeping
inputs small enough for the configured Groq free-tier model. It contains locally
generated adaptations of standard benchmark ideas and new compact selections from
SQuAD. Results are **not official NIAH, RULER, or SQuAD benchmark scores**.

[BibTeX references](multibench_references.bib) are included for the task sources
and operational Groq documentation. Cite the compact construction separately
from the original benchmark papers.

## Data design

The default seed is `20261115`, with `repeats=1`. Each family has three development
items and six evaluation items: **15 development and 30 evaluation items total**.
Evaluation crosses two nominal context lengths, 160 and 360 words, with three
assigned evidence depths, 10%, 50%, and 90%. Development uses nominal 240-word
contexts. The five-item smoke set selects one development item per family and
does not contain evaluation items.

| Family | Task | Gold answer and construction |
|---|---|---|
| `single_needle` | Retrieve the seal associated with one parcel key among other parcel records. | One unique seal identifier; homogeneous records avoid marking the target fact. |
| `multi_needle` | Retrieve three dispersed parcel seals in the requested key order. | Three identifiers separated by commas; requested order is independently shuffled. |
| `variable_tracking` | Follow shuffled static equality statements to a terminal tag. | Deterministic graph traversal; unrelated variables terminate separately. |
| `aggregation` | Apply two filters to a 16-record table, then count records or sum units. | Integer computed independently from the structured records. |
| `real_qa` | Answer a natural-language SQuAD question with complete same-article distractor paragraphs. | Validated original answer spans and aliases; source offsets must match the supporting paragraph. |

Synthetic retrieval identifiers use separate development/evaluation namespaces.
Each real-QA item uses a distinct article, with no article shared between splits.
The source selection excludes the 11 historical article titles and 15 compact-QA
development/evaluation titles already used by this project. The complete excluded
title list is saved in [the construction manifest](multibench_manifest.json).

Gold answers, support annotations, and oracle metadata are evaluation fields.
Only the context and question enter model tasks; labels are never supplied as
candidate answers or verifier evidence. Context construction does not use model
outputs. QA distractor selection uses question/passage text and budgets, rather
than searching gold answers. All supporting source paragraphs and admitted
distractor paragraphs remain complete.

## Length, placement, and difficulty

Each context must fit **3,000 UTF-8 bytes**. The currently frozen default data has
a maximum of 2,304 bytes. Synthetic context lengths match their word targets;
real QA approximates them by admitting complete paragraphs. Read the recorded
`context_words` and `context_utf8_bytes` for actual input lengths.

Assigned depth is a construction setting, not a guarantee that every relevant
fact starts at that percentile. Single-needle placement is quantized to record
boundaries. Multi-needle evidence spans three separated positions. Reasoning
tasks place an intact statement/table block among available filler. Real QA
places its complete supporting paragraph at the nearest available boundary.
Generators preserve measured placement fields as well as the requested depth.
The analysis CSV harmonizes measured placement into `actual_depth_fraction` and
records its origin in `measured_depth_source_field`; it does not replace absent
measurements with the nominal depth.

**Depth is confounded with task difficulty in the reasoning families.** Assigned
depths 10/50/90% use 2/3/4 variable-to-variable tracking links (plus the terminal
tag assignment) and count/sum/count aggregation, respectively. These structural
settings are held fixed across the two context
lengths. Depth plots therefore describe observed combinations of placement and
difficulty; they cannot establish a causal lost-in-the-middle effect. Larger
studies should cross depth, hop count, and operation independently.

## Model and request budget

All three methods use Groq `openai/gpt-oss-120b`, low reasoning effort, and the
same 1,000-token completion allowance. The RSA configuration has three initial
candidates and one synthesis round, with one output from that round. Candidate
temperature is 0.7, aggregation seed is 7, and cross-provider fallback is disabled.
Full public settings are frozen in the construction and run manifests.

Every actual upstream request is checked before transmission using:

```text
sum(UTF-8 bytes of message content + 64 framing reserve per message)
    + 1,000 reserved completion tokens <= 7,600
```

This is a conservative bound for the current plain-text, byte-tokenized message
format, **not an exact model-tokenizer measurement**. It includes later synthesis
messages and RLM history, rather than checking context alone. An over-budget
request fails locally and is recorded; evidence is never silently truncated.

The profile uses concurrency one, eight-second pacing within each client, and
bounded retries that respect provider retry timing. Groq's published free-plan
limits for this model, checked on 2026-11-15, are 30 requests/minute, 1,000
requests/day, 8,000 tokens/minute, and 200,000 tokens/day. Limits are organization
scoped, so keys in one organization share quota. Actual account limits and
remaining allowance can differ; per-client pacing does not coordinate every
root/verifier/proxy request across processes. Consult
[Groq's rate-limit documentation](https://console.groq.com/docs/rate-limits)
and account console before a large run. The request bound protects input size;
it does not guarantee immunity to rolling or daily quota failures.

## Reproduction

Use the installed thesis Python environment and configured Groq credentials from
the repository root. The runner passes isolated settings to child processes;
it preserves `.env` and earlier result directories.

First run the offline checks:

```powershell
python -m unittest discover -s tests -v
```

Inspect the planned evaluation without model requests:

```powershell
python -m experiments.run_multibench --split eval --dry-run --run-id new_id
```

Run a development smoke comparison and then the frozen evaluation:

```powershell
python -m experiments.run_multibench --split eval --preflight-smoke --run-id new_id
```

Replace `new_id` with a fresh run identifier. The smoke phase uses five development
items and requires at least 55 upstream calls. Evaluation uses the same 30 items
for each of three methods, giving 90 method-item observations and at least 330
upstream calls. Root iterations and retries increase these minimum counts; token
quota can be exhausted before the daily request allowance. A standalone smoke
comparison is also available:

```powershell
python -m experiments.run_multibench --split dev --smoke --run-id separate_smoke_id
```

The runner checks dataset fingerprints, copies the exact input bytes to
`results/metrics/multibench_eval/new_id/dataset.json`, and directs every method to
that snapshot. The run manifest records its hash, settings, source fingerprints,
and explicit result filenames. Source fingerprints include project Python files
and the relevant pinned RLM/RSA vendor sources. It verifies saved item order,
questions, gold aliases, dataset hash, and shared profile before accepting a
condition as complete. Existing partial conditions are preserved rather than
silently replaced with newly sampled answers.

After a complete matched run, regenerate the offline analysis from its snapshot:

```powershell
python -m experiments.analyze_multibench --dataset results/metrics/multibench_eval/new_id/dataset.json --run-manifest results/metrics/multibench_eval/new_id/run_manifest.json --output-dir results/graphs/multibench_eval/new_id
```

Regenerate data only when intentionally freezing a new study, **never during a
live run**:

```powershell
python -m src.multibench
```

`python -m src.multibench --repeats 2` prepares independent evaluation replicas,
rather than duplicating rows. It also rewrites the generated data/manifest, so
preserve old snapshots and use a new run ID. Real-QA scaling is limited by the
number of unused eligible source articles; generation fails clearly if there
are too few. Development stays at three items per family. A new generation seed
changes the sampled instances and requires a separately frozen evaluation.

## Thesis analysis and interpretation

The report retains every selected item, including execution and extraction
failures. It reports strict alias-aware exact match, token F1, failure counts,
latency, and recorded token/call usage. It includes descriptive Wilson 95%
intervals and exact two-sided paired McNemar tests for Combined against each
baseline. Holm adjustment covers the predefined **12 hypotheses**: two overall
comparisons plus two comparisons within each of five families.

The output directory contains `analysis.md`, `summary.json`, `per_item.csv`, an
`index.md` gallery, seven primary PNG figures, and an additional diagnostic PNG
when multi-needle items are present:

1. Overall accuracy and uncertainty.
2. Family-by-method performance matrix.
3. Assigned depth-by-length-by-method performance.
4. Family-by-length-by-method performance.
5. Accuracy versus recorded resource usage and latency.
6. Paired wins, losses, and ties.
7. Every item's outcome for all three methods.
8. A separately labelled post-hoc ordered-list diagnostic for multi-needle tasks.

The diagnostic was added after development/evaluation review exposed a metric
artifact: SQuAD punctuation deletion joins identifiers when commas have no
following spaces. It accepts exactly three comma-separated seal identifiers,
ignores comma whitespace and case, and preserves their requested order. Missing,
extra, changed, or reordered identifiers and explanatory prose remain incorrect.
The original frozen primary exact-match and token-F1 scores, graphs, and paired
tests are unchanged. A separate secondary overall accuracy replaces only the
multi-needle scores with this list check. It is explicitly post-hoc, has no new
significance tests, and must not be described as the predeclared primary result.
Token F1 alone cannot check list order.

There are only six evaluation items per family and one stochastic inference per
method/item. Small cells and near-perfect retrieval scores can hide differences
or produce ceiling effects. Wilson intervals assume binomial sampling and are
descriptive for this fixed stratified corpus; they do not measure run-to-run
variation. One run cannot establish broad superiority, even if Combined has the
highest observed score. More independent instances and repeated inference seeds
are needed for stronger conclusions. Public SQuAD may occur in model pretraining,
so article-disjoint selection does not establish absence of training contamination.
These compact contexts fit verification intact and do not demonstrate a benefit
from decomposing genuinely long documents.

Token totals use retained provider usage, not estimates. Combined proxy tokens
are counted once. Direct-client retries and failed RLM trajectories can have
incomplete retained usage, so resource figures describe recorded work rather
than a complete billing audit. Latency includes pacing and quota waits. Read
resource limitations alongside any accuracy-versus-cost comparison.

## Detailed quality and resource graphs

For one fresh evaluation, run `python -m experiments.run_multibench --split eval
--run-id new_id` once. After completion, generate all figures with one offline
command:

```powershell
python -m experiments.analyze_detailed --dataset results/metrics/multibench_eval/new_id/dataset.json --run-manifest results/metrics/multibench_eval/new_id/run_manifest.json --output-dir results/graphs/multibench_eval/new_id --input-usd-per-million 0.15 --output-usd-per-million 0.60 --pricing-source https://console.groq.com/docs/model/openai/gpt-oss-120b
```

The original eight quality figures are joined by twelve resource figures:

9. Overall quality, wall time, estimated USD, LLM attempts and tokens.
10. All principal metrics by benchmark family.
11. Every item latency, empirical latency CDF, mean, median and p95.
12. Input/output token and estimated cost composition.
13. Direct calls, aggregation calls, retries and attempts per item.
14. Accuracy versus time, cost, LLM attempts and tokens.
15. Time, cost, calls and tokens per exact-match answer.
16. Per-benchmark time/cost scatter with call counts and correctness.
17. Quality and resources versus context length and assigned evidence depth.
18. An annotated per-item resource audit across all methods.
19. Cumulative time, estimated cost, calls and tokens in dataset order.
20. Quality and resources by construction difficulty.

`detailed_analysis.md` includes overall and benchmark-level numerical tables.
`method_resources.csv`, `benchmark_resources.csv` and dimension-specific CSVs
reconcile with the expanded `per_item.csv`. Rates must both be supplied explicitly.
They apply uniformly without cache discounts or free-tier allowances; no account
billing claim is made. The example uses Groq's published uncached input/output
rates for `openai/gpt-oss-120b`, checked on 2026-11-17.

Direct inference telemetry is retained on successful and failed new RLM items,
including token usage returned for rejected/truncated responses. Proxy counters
are cumulative and are differenced per question. Tokens reported by the proxy
are counted once. API errors without token usage still prevent an invoice audit.
Historical missing telemetry remains disclosed, and unknown values are blank or
null rather than fabricated zeros. Latency includes unequal client pacing and
provider waits; it is not a pure inference-speed measurement.

## Sources and attribution

- [Needle in a Haystack](https://github.com/gkamradt/needle-in-a-haystack): inspiration for single-fact retrieval and depth variation.
- [NVIDIA RULER](https://github.com/NVIDIA/RULER): inspiration for multiple-needle retrieval, variable tracking, and aggregation families. The local tasks differ from official instances and protocols.
- [SQuAD v1.1](https://rajpurkar.github.io/SQuAD-explorer/): official retained development corpus and validated extractive answer annotations. New compact selections use complete Wikipedia paragraphs; source article titles, URLs, QA IDs, and hashes remain in rows. Data attribution is CC BY-SA 4.0, with SQuAD and source Wikipedia attribution preserved.
- [Construction manifest](multibench_manifest.json): frozen seed, exclusions, family counts, file hashes, budget policy, and model settings.

This guide specifies the protocol and does not assert the outcome of an ongoing
or future live evaluation. Use a completed run's generated analysis for results.
