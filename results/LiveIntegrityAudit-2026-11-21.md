# Live development integrity audit

Read-only inspection at approximately 10:35 local time on 21 November 2026.
No task requests were made by this audit, and no source, dataset or experiment
manifest was changed.

Run: `challenge_improved_2026-11-21_dev` in `results/metrics/challenge_dev`.
The manifest declares all ten development items, Combined first, followed by
RLM and RSA, and the existing `task-specific-exact-v1` scoring policy.

All **80** recorded source fingerprints matched the current files. The frozen
dataset snapshot and original development file both matched the run's dataset
SHA-256. The construction manifest matched its recorded SHA-256. The original
dataset construction fingerprint and current stronger audit implementation are
recorded separately, preserving historical provenance.

The generation path uses only each task's `context` and `question`:
`build_prompt` returns the context, `build_root_prompt` inserts the question,
and the enforced verifier inserts that same question with verbatim source
passages. The direct RSA builder also uses only context and question. Candidate
checking lenses add general instructions rather than references, oracle facts
or support indices. Existing prompt-isolation tests exercise sentinel changes
to those evaluation metadata fields. This is prompt isolation, not proof of
secure process isolation from all files on disk.

At inspection there was no completed Combined checkpoint. Its first root request
recorded `APIConnectionError` retries across the three configured backends.
The local proxy had successfully started and served health and metrics-reset
requests; it had not yet received a task verification request. Consequently,
there is no task score or completed per-item resource total to audit at this
point. The connection failures should be diagnosed as execution/environment
evidence, without treating absent predictions as model reasoning errors or
selecting another dataset or seed for a desired outcome.

The parent agent was notified immediately of the connection failures so it can
follow the required network escalation path and preserve the attempted run.

## Evaluation follow-up: completed Combined and RLM conditions

Inspected at approximately 11:47 local time on 21 November 2026. This follow-up
concerns the separate run `challenge_improved_2026-11-21_eval`. Combined and RLM
had each saved all thirty evaluation items. RSA was still active and partial;
the overall manifest was correctly still `running`. No RSA result is inferred
from its partial checkpoint.

All 80 inference-source hashes still matched. The original evaluation file,
run snapshot, and construction manifest matched their frozen hashes. Both
completed methods retained the exact ordered item IDs, questions, references,
aliases, answer types and context fingerprints from the dataset. Both declared
`evidence-consensus-v3` in their run configuration; RLM's actual route remains
its single direct verifier, as documented in the protocol. The shared model,
reasoning, input/completion bounds, iteration/depth limits and verification
protocol agree with the frozen profile.

Independent scoring with the frozen `task-specific-exact-v1` parser produced:

| Completed method | Typed exact | Execution/verification failures |
|---|---:|---:|
| Combined | 28/30 | 0 |
| RLM | 28/30 | 0 |

Both methods scored 6/6 in temporal updates, multi-hop, source precedence and
ordered constraints, and 4/6 in conditional aggregation. They missed the same
two items, `conditional_aggregation_eval_00` and
`conditional_aggregation_eval_03`. This is evidence for a tie between these
two completed conditions in this run, not evidence of general equivalence or
an improvement over the previous method. No prompt or dataset changes were
made from those outcomes.

The raw runner summaries use historical QA extraction and show different lower
accuracies. Those fields must not replace the prospectively frozen typed
primary metric.

Accounting checks found no invalid or negative direct measurements, no
attempts-below-logical inconsistency, no decreasing cumulative proxy counters,
and no mismatch between proxy backend-attempt totals and physical attempts.
All items used one successful verification attempt with the complete context.
Combined's proxy counters are cumulative and must be counted once, or converted
to per-item differences before summation.

| Completed method | Logical upstream calls | Physical attempts | Recorded prompt tokens | Recorded completion tokens | Sum of item elapsed seconds |
|---|---:|---:|---:|---:|---:|
| Combined | 150 | 184 | 146,851 | 27,529 | 1,138.033 |
| RLM | 60 | 117 | 47,059 | 8,027 | 509.783 |

Combined totals add its thirty direct root calls to the final proxy counters
of 120 logical calls and 139 physical attempts. Its direct roots account for
45 physical attempts. RLM totals come from its direct-inference records for
sixty successful logical calls. These are recorded provider token measurements;
unreported usage remains unknown. Elapsed time includes pacing, retries and
provider waits and is not a pure inference-speed measurement. The matched
three-method analysis must wait for RSA to complete.
