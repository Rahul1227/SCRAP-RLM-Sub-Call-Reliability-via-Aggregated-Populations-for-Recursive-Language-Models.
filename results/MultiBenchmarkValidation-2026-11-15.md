# Multi-benchmark construction and software validation

The new compact suite has five task families: single-needle retrieval,
multiple-needle retrieval, variable tracking, filtered aggregation, and natural
reading-comprehension QA. It contains 15 development and 30 evaluation items.
The five-item live preflight uses development items only.

The independent data audit checked all 36 synthetic development/evaluation gold
answers by parsing their model-visible context and question. It checked all nine
QA items against the retained official SQuAD source, including source IDs, answer
offsets, aliases, complete paragraphs, and support hashes. All checks passed.
All 45 development/evaluation IDs and contexts are unique; the nine QA articles
are distinct and exclude all 26 previously used article titles. The saved suite,
family files, and construction manifest reproduce exactly from the generators.
The maximum context is 2,304 UTF-8 bytes.

The final offline regression suite passed **138 tests**. These include independent
answer oracles; split isolation; label-blind prompts; Unicode and completion
reservation checks; rejection before network calls; immutable input snapshots;
model/settings/reference matching; failure retention; numerical statistical
checks; resource accounting; PNG/export validation; and the separately disclosed
post-hoc ordered-list metric diagnostic.

```powershell
python -m unittest discover -s tests -v
```

The captured result is in [the test log](multibench_offline_tests.log).
Expected failure messages and vendor socket `ResourceWarning` output in that log
are from regression fixtures; the final test result is `OK`.

Every actual upstream request in the multi-benchmark profile must satisfy a
conservative UTF-8 content-byte bound plus 64 framing tokens per message and the
full 1,000-token completion allowance, with a ceiling of 7,600. This is a
conservative operational bound for the current plain byte-tokenized messages,
not an exact tokenization measurement. An oversized request is rejected before
being sent; evidence is never silently truncated. Eight-second client pacing
and provider retry handling address rate limits separately. Daily and shared
organization quotas can still apply.

Engineering development attempts stopped during sandbox/network setup or input
snapshot implementation are retained under `results/metrics/multibench_smoke`
and marked `interrupted_development_only`. They are excluded from the frozen
evaluation. The final five-item development preflight completed all three
methods without execution failures before evaluation began.

See [the complete data and methodology guide](../data/multibench.md) and
[the frozen construction manifest](../data/multibench_manifest.json).
These are compact adaptations of standard task ideas. They do not constitute
official NIAH/RULER/SQuAD scores, a test of long-context decomposition, or evidence
of broad superiority. Nominal depths and actual measured placement differ;
reasoning difficulty also varies with assigned depth. Length/difficulty
structure is matched across the two nominal context lengths.
