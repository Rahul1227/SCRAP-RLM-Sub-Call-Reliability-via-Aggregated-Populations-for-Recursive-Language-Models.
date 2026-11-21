# Combined improvement continuation: frozen before new task inference

Prepared on 21 November 2026 after inspecting the incomplete prior development
smoke, and before collecting new task predictions. Three tiny backend-health
requests succeeded; those requests contained no benchmark questions.

The existing 10 development and 30 evaluation challenge questions, references,
construction manifest, task-specific-exact-v1 scorer and inference profile are
retained byte for byte. The stronger dataset validator independently reconstructs
answers from the visible context and question, checks rule consistency, rejects
extra reference aliases and verifies support locations. This improves validation
of existing data; it does not make a new dataset or change its difficulty. The
construction manifest retains the original generator fingerprint, while each new
run records the actual current source fingerprints, including the new validator.

Aggregation evidence-consensus-v3 adds complementary checking instructions to
candidates two and three, preserves exact identifier distinctions in consensus,
and asks synthesis to verify every link, exclusion and stated precedence. The
first candidate remains the ordinary prompt. Population three plus one synthesis
still uses four successful logical calls per verifier request. Both Combined and
RSA receive the same aggregation implementation. RLM retains its single direct
verifier, shared evidence-selection protocol and common model limits. These
changes are engineering hypotheses until tested; they do not establish an
accuracy improvement or guarantee that Combined wins.

Run Combined first, then RLM, then RSA on all ten development questions. This
changes the earlier prospective order explicitly in a new run. Review execution
and budget validity; do not select a new random seed or another run for a desired
ranking. After validation, collect one complete matched comparison on the
unchanged thirty evaluation questions using the same method order and source.
Retain all items and failures in denominators and preserve interrupted attempts.
Use the typed analyzer, complete per-item exports, recorded resources and the
existing twelve-comparison Holm adjustment. No price assumptions are needed.

The runner now checks frozen source fingerprints before and after every method.
If code changes during inference, preserve the interrupted attempt. Do not mix
implementations across conditions. All source changes must finish before the
live run starts; documentation may be updated to record the observed outcome.

The new comparison measures current methods on the existing challenge cohort.
It is not a same-question v2/v3 ablation, a representative real-world sample,
or evidence of long-context decomposition. Historical compact and multibench
results remain unchanged. Report ties or losses as observed.

## Execution notes

The first new development attempt, `challenge_improved_2026-11-21_dev`,
encountered root-model APIConnectionError across all three configured backends.
It was stopped, its failed first-item checkpoint retained, and its manifest
explicitly marked interrupted. The verifier/proxy received no task request.
An escalated backend-health check then succeeded for all three keys. A new
network-enabled attempt, `challenge_improved_2026-11-21_dev_network`, uses the
same frozen questions, implementation, profile and method order. This addresses
network access; the failed attempt is not replaced or represented as a completed
quality comparison. No task score motivated the restart.

The final complete offline suite passed 232 tests. Additional focused validation
covered request bounds, exact identifier wrappers, comma-list whitespace and
lossless consensus distinctions for decimal JSON. Decimal JSON retains literal
spelling rather than using binary floating-point normalization.
