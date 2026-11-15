# Five-family compact evaluation — 15 November 2026

The combined method obtained the highest frozen primary exact-match score,
29/30, followed by the RLM baseline at 28/30 and RSA alone at 26/30. However,
the combined method's entire one-item advantage over RLM is a comma-spacing
artifact in the generic QA scorer. A separately disclosed ordered-list check
puts both RLM and combined at 29/30. This experiment does not establish a
semantic retrieval or reasoning advantage over the single-verifier baseline.

All **90 evaluation outcomes completed without execution failures**, and the
comparison recorded zero verification-protocol issues. The results are useful
evidence about controlled answer generation, output precision, resource use,
and measurement design under small-input API constraints. They are exploratory,
rather than proof of general superiority.

## Evidence and figures

- [Eight thesis PNGs and gallery](graphs/multibench_eval/matched_v1/index.md)
- [Generated statistical analysis](graphs/multibench_eval/matched_v1/analysis.md)
- [Machine-readable statistics](graphs/multibench_eval/matched_v1/summary.json)
- [Every prediction and plotting dimension](graphs/multibench_eval/matched_v1/per_item.csv)
- [Frozen run manifest and selected result files](metrics/multibench_eval/matched_v1/run_manifest.json)
- [Exact input snapshot](metrics/multibench_eval/matched_v1/dataset.json)
- [Construction, attribution, and reproduction guide](../data/multibench.md)
- [Data/software validation record](MultiBenchmarkValidation-2026-11-15.md)
- [BibTeX references](../data/multibench_references.bib)

## Design

Five families each contribute six evaluation items: single-needle retrieval,
three-needle retrieval in a requested order, variable tracking, filtered
counting/summation, and real-text SQuAD QA. Each family crosses nominal lengths
of 160/360 words with three assigned evidence placements. Development contains
15 separate items; the live preflight selected one development item per family.
The nine natural-text development/evaluation articles exclude all 26 previously
used article titles. Synthetic identifiers use disjoint split namespaces.

The data seed is `20261115`. The same 30 ordered items, source bytes, model,
reasoning setting, completion cap, and aggregation configuration were used for
all conditions. Groq `openai/gpt-oss-120b` used low reasoning effort and a
1,000-token completion cap. Aggregation used three candidates and one synthesis;
both RLM conditions used the same enforced evidence-verification protocol.
The runner created an isolated proxy and passed a fixed profile to child
processes without changing `.env` or earlier experiment files.

Only context and question entered model requests. Gold labels and generation
metadata remained in evaluation code. No evaluation item or failed execution
was removed, and no prediction was replaced or rerun for a better score.
The development preflight completed before evaluation. Original construction
and inference settings stayed fixed throughout evaluation.

## Primary results

Primary scoring is the frozen alias-aware SQuAD-style normalized exact match
and token F1. Intervals are descriptive 95% Wilson intervals.

| Method | Exact match | Token F1 | Exact-match interval | Mean seconds/item | Recorded tokens/item | Recorded upstream calls/item |
|---|---:|---:|---|---:|---:|---:|
| RLM, single verifier | 28/30 — 93.33% | 95.56% | 78.68–98.15% | 5.94 | 1,156.6 | 2.00 |
| RSA alone | 26/30 — 86.67% | 90.07% | 70.32–94.69% | 32.03 | 2,272.7 | 4.03 |
| RLM + RSA combined | 29/30 — 96.67% | 98.89% | 83.33–99.41% | 34.67 | 3,000.5 | 5.10 |

Combined gained one primary exact match and lost none against RLM; its exact
two-sided paired McNemar p-value is **1.0**. Against RSA it gained three and
lost none; p is **0.25**. Holm adjustment over the 12 predefined overall and
family comparisons gives **1.0 for every comparison**. No comparison establishes
a statistically significant advantage. The wide intervals and six-item family
samples limit precision.

## Metric artifact and secondary diagnostic

One RLM answer was `V702595,V513492,V518805`; its reference was
`V702595, V513492, V518805`. RSA had the same formatting difference on another
item. Both outputs satisfy the requested comma-separated identifier format
and preserve the correct order. The generic QA normalizer deletes punctuation,
joining identifiers without spaces into a single token. It therefore gives
these answers zero exact match and zero F1.

The analysis adds an explicitly **post-hoc** diagnostic that parses exactly
three comma-separated identifiers, ignores comma whitespace and case, and
requires the correct identifiers in the requested order. It rejects missing,
extra, changed, or reordered identifiers and explanatory prose. It does not
alter the frozen primary scores, figures, hypothesis tests, or source labels.
No new significance tests are attached to the diagnostic.

| Method | Primary multi-needle | Ordered-list diagnostic | Primary overall | Secondary overall, changing only multi-needle scoring |
|---|---:|---:|---:|---:|
| RLM | 5/6 | 6/6 | 28/30 | 29/30 — 96.67% |
| RSA | 5/6 | 6/6 | 26/30 | 27/30 — 90.00% |
| Combined | 6/6 | 6/6 | 29/30 | 29/30 — 96.67% |

After this diagnostic, all methods answer all 24 synthetic items correctly.
RLM and combined also have identical natural-QA exact-match results, 5/6;
RSA has 3/6. All three miss the same reference span `solar` by returning
`solar energy`, with token F1 0.667. RSA's other two QA misses are verbose
responses where the references request short names. These cases concern
reference precision and response format; they do not establish new factual
reasoning by the combined system. Token F1 is also insensitive to list order,
so F1 alone is unsuitable for assessing ordered retrieval.

## Resource and operational findings

Evaluation retained **192,893 provider-reported tokens**: RLM 34,697, RSA
68,180, and combined 90,016. Combined used 2.59 times RLM's recorded tokens
and took 5.84 times its mean elapsed time per item. Compared with RSA, combined
used 1.32 times the tokens and took 1.08 times the elapsed time. These observed
costs accompany the primary accuracy differences and the secondary RLM tie.

Elapsed time includes the profile's eight-second client pacing and provider
quota waits. Methods ran in a fixed sequential order, so availability and prompt
caching can affect timing. Reported tokens are not a complete billing audit;
direct-client retry usage may be absent. Proxy tokens are already included in
the RLM usage and are counted only once. Recorded upstream call counts include
available proxy/RSA attempt records, while direct retries are incompletely
captured; they should not be presented as exhaustive physical request counts.

The maximum context is **2,304 UTF-8 bytes**. Every upstream request was subject
to a conservative bound using input UTF-8 bytes, 64 framing tokens per message,
and the full reserved completion allowance, capped at 7,600. This is an
operational safeguard, not an exact token count. Evidence was not truncated.
No evaluation execution failed from input size. Groq rate/quota responses did
occur and were recovered using retry handling and configured same-model account
fallback. Daily or organization quotas remain relevant for reproducing a run;
small individual requests do not remove those quotas.

## Text suitable for a thesis discussion

Across 30 compact evaluation items from five task families, the combined method
achieved 96.67% primary exact match, compared with 93.33% for the single-verifier
RLM and 86.67% for RSA alone. These differences were not statistically
significant under exact paired tests with Holm correction. A disclosed
ordered-list diagnostic showed that the apparent advantage over RLM arose
entirely from comma-spacing sensitivity in the generic QA metric: both methods
then scored 29/30. Combined required substantially more recorded tokens and
elapsed time. The results demonstrate reliable execution under the selected
API constraints and illustrate the importance of task-appropriate measurement;
they do not establish superior semantic reasoning or long-context decomposition.

## Limits of interpretation

These are compact adaptations inspired by NIAH/RULER and new selections from
the official SQuAD corpus. They are not official full-benchmark scores. Actual
paragraph boundaries and evidence-block sizes make measured depths differ
from assigned depths. Reasoning structure is matched across the length
settings, but assigned depth also varies hop count or count/sum task type.
Consequently the depth figures cannot isolate a causal lost-in-the-middle effect.

The synthetic tasks exhibit a ceiling after correcting the list-format artifact.
There is one stochastic run per method and one item per family/length/depth cell.
Public SQuAD may have appeared in pretraining. All contexts fit verification
intact, so the experiment does not exercise genuinely long-document decomposition.
The earlier 12-item compact-QA result is a separate cohort and is not pooled
with this evaluation.

## Rebuild the report without inference

```powershell
python -m experiments.analyze_multibench --dataset results/metrics/multibench_eval/matched_v1/dataset.json --run-manifest results/metrics/multibench_eval/matched_v1/run_manifest.json --output-dir results/graphs/multibench_eval/matched_v1
```

The exported summary records the exact dataset/result hashes, frozen inference
source hashes, selected public settings, and the analysis implementation hash.
The list diagnostic is versioned separately and labelled post-hoc.
