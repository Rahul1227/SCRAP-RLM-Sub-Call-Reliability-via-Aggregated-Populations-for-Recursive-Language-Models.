# Source-grounded review of two conditional aggregation errors

Reviewed on 21 November 2026 after Combined and RLM finished their frozen
evaluation conditions. RSA was still running when this review was written;
this document makes no final RSA or three-method ranking claim. No model API
requests, source changes, dataset edits, scorer changes or resampling were used.

The task input was read directly from `context` and `question` in
`data/challenge_qa_eval.json`. The enumeration below was performed from those
visible records rather than by trusting the structured oracle or source parser.
The saved references were then compared against the result. Both references
are correct under the stated rules.

## Saved predictions and evidence coverage

| Item | Question measure | Frozen reference | Combined | RLM |
|---|---|---:|---:|---:|
| `conditional_aggregation_eval_00` | Sum shipment units | 88 | 58 | 58 |
| `conditional_aggregation_eval_03` | Count shipments | 3 | 4 | 4 |

Both methods recorded `execution_failed=false` and
`selected_full_context=true` on both items. These are rule-application errors,
not typed output-format errors or missing-evidence failures. Both completed
methods scored 28/30 under the frozen typed scorer; this review concerns their
two incorrect answers only.

The controlling rule requires west-zone medical shipments with final status
released. The **largest-sequence signed notice** replaces the row status.
Unsigned notices never replace a status, even when newer. Shipments without a
signed notice keep their row status.

## `conditional_aggregation_eval_00`: total units

Every suffix below belongs to the exact prefix `E-CA00-`.

| Shipment | Zone/class | Row status | Applicable signed override | Final status | Units | Included? |
|---|---|---|---|---|---:|---|
| S0 | west/medical | released | sequence 9: held | held | 33 | No |
| S1 | west/medical | held | sequence 7: released | released | 30 | Yes |
| S2 | west/medical | released | none | released | 22 | Yes |
| S3 | east/medical | released | none | released | 12 | No: zone |
| S4 | west/medical | held | none | held | 29 | No |
| S5 | west/general | held | none | held | 10 | No: class |
| S6 | west/medical | held | none | held | 18 | No |
| S7 | west/medical | released | none | released | 36 | Yes |
| S8 | east/general | held | none | held | 24 | No: zone/class |
| S9 | east/medical | released | none | released | 36 | No: zone |

S0 also has an older signed sequence 4 releasing it and an unsigned sequence 15
releasing it. Neither defeats signed sequence 9. S1's signed sequence 7 releases
the held shipment and must be applied even though its row says held.

The qualifying records are S1, S2 and S7. Their units sum to
**30 + 22 + 36 = 88**. The saved prediction **58 = 22 + 36** is consistent with
omitting the released S1 override. The final answer alone cannot establish the
model's internal reasoning, so this numeric correspondence is an explanation
consistent with the error, not an observed reasoning trace.

## `conditional_aggregation_eval_03`: shipment count

Every suffix below belongs to the exact prefix `E-CA03-`.

| Shipment | Zone/class | Row status | Applicable signed override | Final status | Included? |
|---|---|---|---|---|---|
| S0 | west/medical | released | sequence 9: held | held | No |
| S1 | west/medical | held | sequence 7: released | released | Yes |
| S2 | west/medical | released | none | released | Yes |
| S3 | east/medical | released | none | released | No: zone |
| S4 | west/general | released | none | released | No: class |
| S5 | east/general | held | none | held | No: zone/class |
| S6 | west/general | released | none | released | No: class |
| S7 | west/general | released | none | released | No: class |
| S8 | east/general | held | none | held | No: zone/class |
| S9 | west/medical | released | none | released | Yes |

As in item 00, S0's unsigned sequence 15 and older signed sequence 4 do not
override its signed sequence 9 held status. S1's signed sequence 7 releases it.
Only S1, S2 and S9 qualify, so the correct count is **3**. Their units are
irrelevant because this question requests a shipment count.

The prediction **4** matches the number of west/medical rows before final-status
filtering and is consistent with incorrectly retaining S0 after applying S1's
release. Other internal paths to the same number are possible; no specific
unobserved model rationale is claimed.

## Implications and unimplemented next work

The final predictions do not reveal whether Combined's candidate generation,
synthesis or majority guard caused these errors. Agreement between its final
answer and the single verifier is evidence of a shared failure on these items,
not proof of a particular aggregation mechanism or proof that population
verification can never help.

A defensible next engineering experiment would construct an explicit ledger
from visible source records: shipment ID, zone/class, row status, every notice's
signature and sequence, selected final status, inclusion decision and requested
count or unit contribution. An independent calculation could check that ledger
before final synthesis. Such a method would require provenance checks, complete
call/token accounting and comparison against equal-budget controls. It must not
receive references, support indices or oracle metadata.

That method is **not implemented or validated by this review**. These held-out
errors may motivate future work but must not become an undisclosed tuning loop
on the current evaluation. Any subsequent change needs development validation
and a separately frozen evaluation protocol. The existing v1 data, references,
predictions and complete outcomes remain preserved.

## Artifacts inspected

- Frozen input: `data/challenge_qa_eval.json`.
- Combined output:
  `results/metrics/challenge_eval/challenge_improved_2026-11-21_eval/combined_2026-11-21_11-18-11.json`.
- RLM output:
  `results/metrics/challenge_eval/challenge_improved_2026-11-21_eval/baseline_rlm_2026-11-21_11-37-19.json`.

The separate live integrity audit records matching source/input fingerprints
and validates the completed methods' resource accounting. This document does
not replace the eventual complete matched-run analysis.
