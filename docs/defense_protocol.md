# Defense protocol and prospective evaluation

This document separates the evidence already collected from a proposed next
experiment. It does not register an experiment retrospectively, change historical
scores, or assert that the proposed controls are implemented. Freeze a new
protocol, code revision, dataset and analysis plan before collecting new outcomes.

## What can be defended today

The research question is whether population aggregation improves the reliability
of an RLM's evidence-verification subcall, and what resources that improvement
requires. The contribution is a controlled comparison of three execution routes,
an evidence-verification interface, auditable predictions, and explicit assessment
of quality/resource tradeoffs. A favorable result is a hypothesis, not a required
property of the implementation.

In the [30-item matched evaluation](../results/MultiBenchmarkEvaluation-2026-11-15.md),
combined obtained 29/30 frozen primary exact matches, RLM 28/30 and RSA 26/30.
The combined versus RLM difference disappears under the disclosed ordered-list
diagnostic: both are 29/30. Exact paired two-sided p-values are 1.0 versus RLM
and 0.25 versus RSA; the existing Holm-adjusted comparisons are not significant.
All 24 synthetic items are correct for every method under the diagnostic. This
is evidence of a ceiling and scorer sensitivity, not a demonstrated reasoning
advantage. The earlier 12-item compact QA cohort remains a separate experiment.

Combined used 90,016 recorded tokens versus 34,697 for RLM and 68,180 for RSA.
Mean elapsed seconds were 34.67, 5.94 and 32.03 respectively. These measurements
include pacing and quota waits, and direct retries are incompletely recorded.
They are neither pure inference latency nor a complete billing audit. Do not
label the combined method faster, cheaper, or generally superior on this evidence.

The [architecture review](../results/architecture_review/review.md) records
verification-state mutation, per-client pacing, interruption/persistence and
accounting limitations. Describe the verifier as a controlled experimental
protocol, not an adversarial security boundary. Saved evaluations contain no
reported evidence of the demonstrated bypass, but passing ordinary unit tests
does not prove that generated Python is isolated from protocol state or labels.

## Explicit hypotheses and decision rules

The prospective parser is implemented in
[src/task_scoring.py](../src/task_scoring.py) as
`score_task(prediction, references, answer_type)` with version
`task-specific-exact-v1`. Supported types are `qa`, `identifier`,
`ordered_identifiers`, `integer`, and `decimal`. Numeric parsing uses exact
Decimal comparison; units, grouping commas, exponent notation and trailing
sentence punctuation are rejected. Identifiers use case-sensitive ASCII
letters/digits/underscore initially, followed by those characters, dots or
hyphens. Only a bare answer or a whole plain answer-label/boxed wrapper is
accepted for typed outputs. QA delegates the existing QA scorer and records its
version separately. The module validates reference syntax and preserves ordered
list cardinality. Semantic regression tests cover signs, decimals, units,
ordering, malformed references and prose rejection.

This API is not wired into historical primary scoring or live runners. A future
dataset must assign explicit answer types, freeze that schema and version, and
apply execution-failure overrides before using it for confirmatory evaluation.
The repeated/equal-budget controls and new inference campaign below remain
proposals.

For a new suite, define task-aware success before inference: ordered lists
preserve order and cardinality; identifiers preserve their characters; numeric
parsers preserve signs, decimal points and required units; natural QA uses frozen
aliases. Invalid output, extraction failure, timeout, and execution failure count
as incorrect. Keep the original scorer on historical artifacts; any additional
historical rescore is labelled exploratory.

The primary estimand is combined minus baseline task-success probability on the
specified suite, averaged over the preregistered repetitions. The two baselines
are single-verifier RLM and standalone RSA. Report each difference separately.
Before a run, select a minimum practically meaningful gain (proposed: 0.03, or
three percentage points), an acceptable resource increase, and the exact
uncertainty procedure. A positive point estimate alone does not establish a gain.

Distinguish these claims:

- **Observed quality:** higher mean success on the frozen suite.
- **Supported quality advantage:** a positive paired difference with the
  preregistered adjusted uncertainty/test criterion satisfied.
- **Practical advantage:** a supported gain large enough for the declared use
  case and within its predeclared time/call/token budget.
- **Efficiency advantage:** comparable quality with fewer measured resources,
  or higher quality at the same declared resource budget.

If a claim fails its criterion, report that outcome. Do not switch the primary
metric, drop failed items, select a favorable repetition, or stop when a p-value
crosses a threshold. An inconclusive or unfavorable result can still identify
when aggregation adds no value and strengthen the thesis's engineering finding.

## Proposed next experiment: freeze before execution

1. Use development data to fix parsers, prompts, budgets, failure policy and
   difficulty. Generate a new held-out suite with new seeds/source articles;
   the already examined evaluation is now historical evidence. Exclude every
   previously used natural-text article. Preserve generation metadata and exact
   input bytes, but keep answers and oracle metadata outside model requests.
2. A concrete initial design is five families, two supported context lengths,
   three evidence placements, two independently varied difficulty levels and
   five independent items per cell: 300 items. Cross difficulty with placement;
   the current generator couples tracking hops and count/sum type to depth.
   Select the exact lengths on development data within provider constraints.
   Reject or redesign cells that cannot fit; do not truncate evaluation evidence.
3. Run six repetitions of every method on the same items. Assign each of the
   six possible method orders to one repetition using a frozen schedule. Keep
   within-repetition item order identical across methods and record the complete
   schedule. Prefer item/block interleaving after run/item telemetry supports it;
   whole-condition order balancing only reduces, rather than eliminates,
   provider-load and caching confounds.
4. Treat 300 distinct items as the generalization units and the six responses
   to each item as stochastic repetitions, not 1,800 independent tasks. Record
   shared source/template clusters where relevant. Report item-averaged paired
   differences, between-repetition variability, and a frozen stratified paired
   cluster bootstrap over independent items (or source clusters), retaining all
   six repetitions of a sampled item. Family strata and bootstrap seed/count
   belong in the manifest. With few independent source clusters, report the
   limitation rather than pretend the effective sample size is 300.
5. Keep per-family results descriptive unless registered as separate hypotheses.
   Register two default-budget and two equal-call-budget contrasts; apply Holm
   adjustment across those four confirmatory tests. Freeze the exact bootstrap
   interval/test construction and multiplicity procedure in executable analysis
   code and validate it on simulated null and known-effect data before inference.
   Do not treat unadjusted intervals as multiplicity-adjusted evidence.
6. The default three-method route needs at least 300 x 6 x 11 = **19,800**
   upstream logical calls before retries, extra root iterations, development
   checks or ablations. Price/token/physical-attempt ceilings and an operational
   stop policy must be registered before starting. This item count is a design
   proposal, not a claim of adequate statistical power: use development-only
   discordance/variance estimates to simulate power for the chosen gain and
   adjust the prospective sample size before freezing it.

Repeating with a sampling seed does not guarantee deterministic hosted inference.
Record supported sampling settings, model identifiers, time windows, account quota
scope identifiers without secrets, public endpoint identity, dependency versions,
vendor revisions, source/data hashes and a clean Git revision. Save incomplete
and interrupted outcomes with their attempt history. A run interrupted by a
registered global budget stop must be labelled incomplete; do not present the
completed prefix as the full confirmatory evaluation.

## Equal-budget controls and mechanism ablations

The present default comparison intentionally spends different amounts: roughly
two, four and five successful calls per item for RLM, RSA and combined. Therefore
any quality gain may be explained by additional compute. Add a separate
five-logical-call condition for each method and name it explicitly:

| Condition | Proposed five-call route | What it tests |
|---|---|---|
| Combined | One root + three candidates + one synthesis | Reference combined route |
| RLM with repeated verification | One root + four direct evidence verifiers; deterministic vote | Whether extra independent samples explain the gain |
| Standalone RSA, matched calls | Four full-context candidates + one synthesis | Whether a controller helps at the same call count |

Freeze strict voting equivalence and ties without consulting gold (for example,
first candidate among the tied maximum groups). Do not use semantic grouping
that erases signs, units, identities or list order. Keep candidate temperature,
model and completion cap matched where their roles permit. This is a call-budget
control only: requests differ in token length, generated tokens and serial depth.
Report actual tokens/time too, and add an independently specified token-budget
comparison if making a token-efficiency claim. Current entry points do not yet
implement all these routes; changing population size alone does not implement
the repeated-verifier control.

Useful separately labelled ablations are one versus three candidates; voting
versus synthesis; consensus guard enabled versus disabled; full context versus
validated evidence selection; and a deterministic full-context verification
controller versus an RLM-selected passage. Change one factor at a time. Retain
the full candidate/synthesis trace so a claimed correction can be attributed to
the mechanism. Treat these as exploratory unless their hypotheses and adjustment
family were included before collecting outcomes.

Compact tasks exercise output/verifier reliability. A long-context follow-up
must exceed direct verification capacity, require distributed evidence, and
report evidence completeness, extraction/decomposition failures and fallback
rate. Do not claim this has been demonstrated by 160/360-word adaptations.

## Measurements and operational prerequisites

For each item retain outcome, task-aware score, original primary score, token
F1 where meaningful, elapsed time, logical calls, physical attempts, retries,
failed/unknown-usage attempts, input/output tokens, verifier/proxy activity and
full-context fallback. Derive resources per attempted item and per correct
answer using the entire attempted cohort, including resources wasted on failures.
If there are zero correct answers, per-correct resource is undefined, not zero.

Report totals, mean, median and p95 latency; calls and tokens per correct answer;
failure rate; paired quality/resource deltas; and quality/resource Pareto status.
Show family-level results with denominators. Never equate a logical proxy request
with one upstream inference call, and never add proxy token usage a second time
when it is already included in client totals.

Dollar estimates require explicit dated input/output rates, currency and source.
Without rates, monetary cost is unknown; tokens and calls remain reportable.
Provider-reported usage from retained responses gives a recorded-usage estimate,
not necessarily invoiced charges. Failed attempts with missing usage prevent a
complete bill estimate. Keep unknown coverage visible instead of substituting
zero. Separate measured API time, limiter queueing, retry backoff and total
elapsed time once instrumentation supports that split; historical data cannot
recover these components reliably.

Before a large prospective run, close the review's material gaps: atomically
persist checkpoints, validate all behavior-changing settings, count failed
executions consistently, impose run/item deadlines and attempt ceilings, capture
attempts even on failure, and coordinate pacing across root and verifier clients.
An isolated worker with parent-owned verification events is needed before making
strong trusted-state claims. Regression tests should reproduce the known failure
cases; separately run an inexpensive development smoke comparison before spending
the evaluation budget. A smoke pass validates execution, not the hypothesis.

## Questions to prepare for the defense

**Why combine these techniques?** The controller can select evidence, while the
population can reduce dependence on one verifier answer. That is a mechanism
hypothesis. Correlated errors, bad evidence or a misleading synthesis can defeat
it, so the thesis measures those outcomes instead of assuming independence.

**Did combined beat both baselines?** It had the highest frozen primary score in
the 30-item run, but tied RLM after the disclosed list-format diagnostic. Neither
paired comparison was significant. This result supports execution reliability
and identifies measurement issues; it does not prove semantic superiority.

**Is the gain worth the cost?** The saved run shows substantially greater time
and recorded token use than RLM. The answer depends on the use case's tolerance
for errors and resource limits. Predeclared equal-budget controls are required
to separate aggregation benefits from spending more compute.

**Are these official benchmark scores?** No. They are compact adaptations plus
new selections from public SQuAD, with a disclosed construction protocol.
Public corpus exposure in pretraining remains possible. Synthetic generation
reduces exact memorization concerns but can introduce template-specific shortcuts.

**Did you tune on the test set?** The saved primary metric and predictions remain
frozen. The ordered-list parser was introduced after observing a scoring artifact
and is labelled post hoc. Future parser/prompt choices must be frozen using
development data before testing on a newly held-out suite.

**What would falsify your hypothesis?** A sufficiently precise zero/negative
paired difference, gains that disappear at equal compute, correlated candidate
errors, or costs exceeding the registered practical limit. The report must retain
such results. The value of the thesis is an auditable answer to the question,
including identifying conditions where aggregation should not be used.
