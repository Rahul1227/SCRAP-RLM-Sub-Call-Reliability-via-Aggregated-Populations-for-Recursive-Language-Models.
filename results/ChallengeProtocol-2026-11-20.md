# Exploratory multi-evidence challenge: protocol before inference

Prepared on 20 November 2026, before any model outputs on this new suite.

The purpose is to test the proposed benefit of population verification on tasks
that require combining several pieces of evidence. This is a targeted synthetic
stress test for a Stage I investigation. It is not a representative sample of
real-world tasks, a guarantee of a Combined win, or a new official benchmark.

The earlier 12-item compact QA study recorded 9/12 RLM, 9/12 RSA and 11/12
Combined. The first 30-item multibench run recorded 28/30, 26/30 and 29/30. A later
run on those same 30 items recorded 29/30, 27/30 and 28/30. These results remain
unchanged and must not be discarded or pooled as independent questions. The new
challenge is a different cohort; differences across cohorts do not isolate a
method improvement.

## Dataset and selection

- Generate the new suite deterministically with seed `20261120`.
- Use five families: temporal updates, multi-hop relations, conditional
  aggregation, source precedence, and ordered constraints.
- Use two development and six evaluation questions per family: 10 development
  and 30 evaluation questions. A five-item smoke subset takes the first
  development question from each family.
- Retain every generated evaluation item. Do not query a model during
  construction, filter cases by method outcomes, alter gold references after
  inference, or stop after a favourable score.
- Use distinct split namespaces and new synthetic records. Define the answer
  from source facts and explicit rules, independently of model output.
- Freeze complete dataset bytes, construction metadata, answer types, scoring
  version, inference profile and source hashes in the run manifest.
- Keep earlier datasets unchanged. The new files use `data/challenge_qa_*` and
  their results use a separate `challenge_*` namespace.

Development smoke is an execution and budget check. It is not a search for a
winning random seed. If a task defect or execution-budget problem is found,
document the defect and the repair before inference on the evaluation split.
Preserve any attempted development run. If evaluation has started, preserve its
attempt and do not silently replace cases or resample incorrect predictions.

## Pre-inference construction checks

An independent context-and-question parser recomputed the gold for all 40 unique
items and the five reused smoke records. A reviewer also manually solved one
evaluation item per family. Development and evaluation IDs and context hashes
are disjoint. All gold references satisfy the declared answer syntax.

Before task inference, the review found and removed record-index clues in answer
identifiers and varied the initially fixed aggregation counts. These were
construction checks, not changes selected from model performance. Three tiny
account-health requests returning `OK` were the only provider requests at this
stage; they used no challenge questions.

The resulting evaluation SHA-256 is
`fc33890f6d2f4e05be8a8bf843a756aaf8d10015aa8a2274e8d5ffb6427c7bb3`.
Contexts contain 481–502 words and at most 3,727 UTF-8 bytes. The generator and
scorer fingerprints are recorded in the construction manifest. Automated checks
also cover complete verification and synthesis request bounds.

## Methods and resources

Use the three existing execution routes without weakening either baseline or
changing aggregation based on evaluation answers. Keep the common
`src.multibench.PROFILE`: Groq `openai/gpt-oss-120b`, low reasoning effort,
1,000-token completion allowance, 7,600 conservative request bound, population
three, one synthesis, sampling temperature 0.7, aggregation seed seven, six RLM
iterations, depth two, per-client concurrency one, eight-second client pacing,
three retries and no cross-provider fallback.

The fixed method order is RLM, RSA, Combined. All methods see the same questions
and context. Gold answers, oracle metadata and support indices are not supplied
to the task prompts. Baseline prompts retain the existing route differences;
these and unequal compute remain limitations of causal interpretation.

Minimum successful upstream logical calls are 55 for development smoke and 330
for evaluation. Retries and extra controller iterations can add work. Report
recorded wall time, tokens, logical calls, physical attempts, retries and failures.
Wall time includes pacing and provider waits. Unknown usage remains unknown;
no billing claim is planned.

## Primary scoring and analysis

Freeze `src.task_scoring.SCORING_VERSION = task-specific-exact-v1` before new
inference. Each item declares its answer type. Ordered identifiers must preserve
order and cardinality; integers are exact; identifiers are case-sensitive.
The same parser and aliases apply to all three methods. Invalid outputs and
execution failures score as incorrect. Keep all 30 items in every denominator.

The primary metric is typed exact task success. Historical QA and legacy runner
accuracy fields are not the primary metric for this new suite. They may remain
in raw output for provenance; a different scorer on a new prospective cohort is
not a retrospective change to historical scores.

Report overall and family counts, per-item predictions, execution failures and
resources. Report Combined-versus-each-baseline paired wins, losses and ties.
Use exact two-sided McNemar tests and Holm adjustment across the two overall
comparisons and ten family comparisons. The 30-item fixed targeted suite has
low power and does not support a general superiority or equivalence claim.
Family comparisons have only six items. One evaluation per method/item does
not estimate between-run variance.

Do not change scoring, drop items, select another repetition, or rewrite the
conclusion to obtain the desired ranking. Report the complete result whether
Combined wins, ties, or loses. Report preparation remains paused until the
requested experiment is handled.
