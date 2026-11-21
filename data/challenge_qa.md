# Targeted multi-evidence challenge

This is a new, explicitly exploratory synthetic suite. It tests whether a method
can combine several records and apply stated rules. It does not promise that
Combined, RLM, or RSA will win. It is not an official benchmark or a random sample
of real tasks. It does not test long-document decomposition.

The construction was fixed before task-model responses. No item is included,
removed, or changed because of a model's score. A pre-inference quality review
found that the first construction encoded some winning variants in identifier
suffixes and kept some count answers constant. Those construction shortcuts were
removed before any challenge-task inference. Opaque values now use random codes.
Dates, correction sequence numbers, eligibility conditions, and matching counts
vary deterministically. This was a source-data audit, not output-based tuning.

## Files and split

- `challenge_qa_dev.json`: 10 development questions, two per family.
- `challenge_qa_eval.json`: 30 evaluation questions, six per family.
- `challenge_qa_smoke.json`: the first development question in each family, five
  questions total. Smoke is for execution and request-budget checks. Its score
  must not determine whether a dataset is selected for evaluation.
- `challenge_qa_manifest.json`: hashes, construction version, seed, counts,
  scoring version, and selection rules.

Master seed: `20261120`. The development seed is the master plus 1,009; the
evaluation seed is the master plus 1,000,003. Per-item random generators also
include family, split, and item index. Development identifiers begin with `D-`;
evaluation identifiers begin with `E-`. No context or item ID is shared between
the two splits. The smoke set is a documented subset of development, not a third
independent split.

## Task families

| Family | Required work | Answer type |
|---|---|---|
| `temporal_updates` | Resolve an as-of permit from effective dates, station identity, and cancellation filing dates. Ignore future updates and future cancellations. | `identifier` |
| `multi_hop` | Follow dispatch to route, route to team, team to cabinet, and cabinet to seal. Competing chains are irrelevant. | `identifier` |
| `conditional_aggregation` | Filter shipment zone and class. Apply the latest signed status override, ignore unsigned notices, then count shipments or sum units as requested. | `integer` |
| `source_precedence` | Resolve a permit using a signed register and the latest applicable signed correction. Drafts, unsigned corrections, other sites, and other registers do not apply. | `identifier` |
| `ordered_constraints` | Choose an active, date-valid certificate for each queried asset, breaking eligible ties by latest issue date. Return three identifiers in query order. | `ordered_identifiers` |

Rules are stated in each context. Records use ordinary fields, not “gold,”
“support,” or “correct answer” labels. Required records and rule paragraphs are
spread among other records and complete office notes. The notes do not change
operational assignments. Their purpose is to separate evidence without hiding an
unstated rule. This is a controlled, readable construction, not a natural corpus.

The generator computes references from structured facts through an independent
deterministic oracle. It never reads a model answer. An independent source-only
audit also parsed context and question and recovered all saved references. Gold
answers, aliases, oracle fields, and support positions are evaluation metadata.
Only `context` and `question` are intended model input. A provenance check in a
shared process is not proof that generated Python is securely isolated from all
metadata.

## Length and request budget

Every context has 450–650 words and at most 5,000 UTF-8 bytes. The default frozen
suite has 481–502 words and at most 3,727 UTF-8 bytes. Complete records are kept;
there is no evidence truncation. Measured support positions are saved. No nominal
depth experiment is claimed, and depth is not a causal factor in this suite.

Offline tests build actual direct-task, root, and verifier messages. They also
build synthesis messages with all three short candidate answers and additional
whitespace reserve. Their conservative request bounds, including 1,000 reserved
completion tokens, fit within 7,600. This does not guarantee that every possible
long candidate response or expanded controller history will fit. The live client
must check each actual request. An over-budget request must remain a recorded
failure, rather than trigger silent truncation or a score-based replacement.

## Frozen primary scoring

The primary metric is `task_specific_exact`, using
`task-specific-exact-v1` in `src/task_scoring.py`. The manifest freezes this choice
before task inference. All three methods must use the same answer types and
references. Identifier case and punctuation matter. Integer answers must satisfy
the exact integer parser. Ordered lists allow whitespace around ASCII commas,
but preserve list length, identifier syntax, and order. A bare answer or a whole
accepted answer wrapper is permitted by the existing parser.

An execution failure is always incorrect, even if stale text matches a reference.
All 30 selected evaluation items remain in each method's denominator. Historical
QA-style scores can be shown as secondary diagnostics, with a separate label.
They must not replace the frozen primary metric after observing results.

This suite was designed after earlier exploratory work identified a ceiling and
formatting issues. It is a new targeted experiment, not retrospective validation
of an earlier hypothesis. Method rankings and effect sizes remain unknown until
the evaluation runs. Small family counts limit generalisation. A favourable
point estimate would not establish general superiority or isolate aggregation
from its extra calls and tokens.

## Construction and offline checks

From the repository root, construction is:

```powershell
python -m src.challenge_benchmark
python -m unittest tests.test_challenge_benchmark -v
```

Construction writes the challenge files and their hashes. Do not regenerate or
edit them during a live run. A changed construction requires a new version,
manifest, run identifier, and explicit explanation. Keep the original frozen
inputs and all outcomes.

Tests cover deterministic generation, disjoint splits, reference syntax,
date/cancellation rules, signed status overrides, source precedence, four-link
joins, ordered eligibility, opaque answer values, variable count answers,
source-to-oracle consistency, prompt isolation of evaluation metadata, context
budgets, actual prompt/synthesis bounds, and saved file hashes. They use mocked
provider responses and make no live model requests.

Use the generalised evaluation runner with the explicit challenge dataset and
manifest. Keep a new run directory for each smoke or evaluation. Record model,
sampling, calls, tokens, retries, failures, method order, and source hashes.
The usual three routes need at least 55 upstream logical calls for the five-item
smoke comparison, and at least 330 for the complete 30-item comparison. Retries
and additional root iterations can add work. Do not repeat evaluations to select
a favourable score.
