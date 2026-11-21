# Consensus implementation review — 21 November 2026

Read-only review of the frozen `evidence-consensus-v3` implementation in
`src/aggregator.py`. No task-model requests, dataset edits, source edits or
held-out prediction inspection were used for this review.

Three concrete issues found during the pre-freeze review were repaired before
the live development comparison:

| Issue in the intermediate implementation | Verified final behavior |
|---|---|
| Legacy labeled-answer cleanup removed periods and surrounding underscores even for exact identifiers. `Answer: Key-A.` and `Answer: _Key-A_` could both acquire the same voting key as `Key-A`. | Whole boxed/labeled wrappers are extracted separately for exact tasks. Identifier punctuation, underscores, case and leading zeros remain meaningful. |
| List spacing normalization recognized only “comma-separated,” missing the existing challenge wording “identifiers separated by ASCII commas.” | Both forms recognize whitespace around commas as presentation while preserving member case, order and cardinality. |
| Parsing JSON decimals through binary floats merged distinct large values; exponent overflow mapped different values to `Infinity`. | JSON decimal/exponent tokens trigger conservative retention of the literal answer. They are not rounded or converted to infinity. Integer-only JSON still permits whitespace/key-order normalization; duplicate keys and nonfinite constants retain their literal text. |

The final decimal strategy deliberately does not merge equivalent spellings such
as `[1.0]` and `[1.00]`. This can split a consensus, but avoids creating agreement
by lossy numeric conversion or by conflating numbers with strings.

Nine direct offline assertions independently reproduced and verified these
repairs, including the actual ASCII-comma wording, case/order distinctions,
punctuation-preserving wrappers, large decimals and exponent overflow. The full
validation record, `results/final_full_validation_2026-11-21.log`, records **232
passing tests** (`Ran 232 tests in 129.573s`, `OK`).

These checks establish engineering behavior, not benchmark accuracy gains.
Complementary candidate prompts and stricter consensus remain method changes to
be evaluated on the frozen development/evaluation datasets. They do not establish
that Combined outperforms RLM, RSA, or its previous version. No source file was
changed during this final review or while live inference was in progress.
