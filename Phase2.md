# Phase 2: Diagnosing the Combined Condition

## Where this picks up

`Phase2Changes.md` (your other agent's work) fixed the experiment *design*:
forced sub-call protocol, matched S-NIAH dataset across all three conditions,
honest proxy telemetry, free-tier-sized aggregation budget. That work is
sound and I'm not redoing it.

But the most recent real run under that design shows the **combined
condition is currently broken, not just worse**:

| Condition | File | Accuracy | What happened |
|---|---|---|---|
| `baseline_rlm` | `baseline_rlm_2026-09-11_12-36-13.json` | 4/7 (0.57) | Runs, real answers, real mix of correct/wrong |
| `baseline_rsa_long_context` | `baseline_rsa_long_context_2026-09-11_12-40-30.json` | 4/7 (0.57) | Runs; all 3 failures are on the "long" (~8,000-word) tier |
| `combined` | `combined_2026-09-11_12-55-41.json` | 0/7 (0.00) | **Every example failed. `proxy_requests: 0` on every single example -- the proxy was never once called.** |

So right now there's nothing to compare: the combined run produced zero real
answers. Before anything can be said about whether aggregation helps RLM's
sub-calls, this has to actually run.

## Root cause: not found yet, because it was never recorded

`run_combined.py` (and `run_baseline_rlm.py`, `run_baseline_rsa.py`) all
catch the per-example exception, print it to stdout, and then throw the
exception object away:

```python
except Exception as exc:
    print(f"  FAILED: {exc}")          # only place this ever went
    predictions.append(ERROR_PLACEHOLDER)
```

The saved JSON only has `"prediction": "[ERROR: no answer produced]"` -- no
indication of *why*. I read the matching raw RLM trajectory log
(`combined_rlm_proxy_2026-09-11_12-55-41_f7057d3b.jsonl`) to see if the
exception was visible there instead. It isn't -- that log only records
completed REPL iterations, not the exception that ends the run. What it does
show: on the examples that got at least one iteration in, the model spent
its turns re-inspecting `context` (printing slices, running regexes) and
never reached the `llm_query` call the evaluation protocol requires, before
something ended the run. Several other examples failed in under 2 seconds --
too fast for even one real Groq round trip, which points at something
failing before any model call happens (e.g. in RLM's own construction or
REPL environment setup), not a proxy-side problem. That's a plausible lead,
not a confirmed cause -- I'm not going to write it into `Progress.md` as a
finding until there's an actual captured error message behind it.

## What I changed

`experiments/run_combined.py`, `run_baseline_rlm.py`, `run_baseline_rsa.py`:
the exception handlers now save `error_type` (exception class name) and
`error_message` (`str(exc)`) into each failed example's record, in addition
to printing them. Nothing else about run behavior changes -- same retries,
same fault isolation, same per-example save-as-you-go. This is the smallest
possible change that turns "it failed" into "it failed because X," which is
what's actually needed to fix the real bug.

I did not touch `src/aggregator.py`, `src/proxy_server.py`, `src/nim_client.py`,
or any prompt/scoring logic. I don't yet know if the bug lives in the RLM
integration, the proxy, or something environmental (temp file locks, REPL
env reuse across the 7 sequential `RLM(...)` constructions in the loop) --
guessing which one and patching it now would be exactly the kind of
unverified fix `Phase2Changes.md` was written to prevent.

## One real, already-diagnosable finding from this run

`baseline_rsa_long_context` fails on all 3 "long" tier examples
(~8,000 words), and the error path is understood: `src/nim_client.py`
already treats HTTP 413 ("request too large") as non-retryable, because
Groq's per-request token cap (prompt + completion together) can't be fixed
by waiting and retrying. RSA-alone sends the *entire* context in every
candidate/synthesis call -- for the long tier that's large enough to blow the
per-request cap outright, so the whole example fails immediately with no
answer. RLM does not have this problem on the same examples, because its
REPL slices the context down to a short supporting passage before ever
calling out to a model.

This is worth keeping for the writeup regardless of how the combined bug
resolves: **RSA-style aggregation without RLM's decomposition step cannot
even attempt long-context items that exceed the model's per-request token
budget.** That's a structural argument for combining the two methods, not
just an empirical one -- but it's a difference in what each method *can
attempt*, not evidence about which one performs better once both can run.

## What has to happen before we can say anything about the thesis claim

1. Re-run the 7-example `combined` condition (same command as before,
   `python -m experiments.run_combined`, proxy running first). Cost is the
   same ~28-call lower bound as last time -- this doesn't need a bigger run,
   it needs a working one.
2. Read back `error_type`/`error_message` from the new metrics JSON -- paste
   it here or share the file -- and we diagnose the actual cause instead of
   guessing.
3. Fix that specific bug.
4. Re-run all three conditions from scratch on the same 7 examples (per
   `Phase2Changes.md`'s own rule: method changes invalidate prior runs,
   don't mix old and new result files).
5. Only then look at the three accuracy numbers together.

## Update: combined pipeline is now working

Re-ran with the exception-capture fix in place (`combined_2026-09-13_22-38-31.json`).
Good news first: **the proxy is actually being hit now.** Every example shows
`proxy_requests` incrementing and `proxy_upstream_calls` landing at exactly 4
per request (3 candidates + 1 synthesis, matching `POPULATION_SIZE=3` /
`AGGREGATION_OUTPUTS_PER_ROUND=1`). That confirms the combined architecture
itself -- RLM depth-1 sub-call -> proxy -> aggregator -> Groq -> synthesized
answer back to RLM -- is working end to end. The earlier 0/7-with-zero-proxy-
calls run was a bug, not a real result; this one is real.

Raw accuracy on this run: 1/7 (0.14), versus 4/7 (0.57) for both baselines
from the 2026-09-11 session (same 7 example IDs, same `run_config`). Before
taking that at face value, I read every example:

| id | combined prediction | gold | why it scored wrong |
|---|---|---|---|
| short_10pct | "1 August 1944" | August 1944 | extra word, otherwise correct |
| short_50pct | "Outside linebacker." | linebacker | extra word, otherwise correct |
| medium_10pct | "Carbon fixation." | the Calvin cycle | genuinely a different (arguably also defensible) answer |
| medium_50pct | "The Middle Rhine Valley is considered the epitome of the Rhine romanticism." | Middle Rhine Valley | full sentence, otherwise correct |
| long_10pct | "...created in **1996**." | 1996 | scored correct (extractor already handles this case) |
| long_50pct | `[ERROR: no answer produced]` | compounds of oxygen | real error -- see below |
| long_25pct | `""` (empty) | 17% | real failure -- empty completion, extraction_failed |

Three of the five non-crashed examples are content-correct but scored wrong
because `src/scoring.py` only did SQuAD-style exact match against a single
gold string, with no credit for a correct answer wrapped in extra words. This
isn't a combined-specific problem -- it's a scorer limitation that happens to
bite combined harder here, because aggregation-synthesis naturally produces
fuller sentences than a single terse candidate.

**Fix applied (`src/scoring.py`):** added a word-boundary substring fallback
-- if the gold phrase appears intact inside the extracted answer, it counts
as correct with `match_type: "contains"` recorded (not silently merged into
`"exact"`, so this is always auditable in the output). This mirrors what the
official SQuAD metric already does by pairing exact-match with token-F1; this
project only had the EM half implemented. Guarded against short/numeric gold
answers, where accidental containment is more likely and exact numeric
matching already covers it correctly.

This is a symmetric change -- it can only turn wrong->correct, and it applies
identically to `baseline_rlm` and `baseline_rsa_long_context` if you rescore
them too. It is not a combined-specific adjustment, and I'm flagging that
explicitly rather than let a scoring change quietly move the number in the
direction the thesis wants.

**Re-score existing files with the fix, no new API calls:**
```powershell
conda activate thesis-rlm
cd C:\Users\KIIT01\Desktop\Thesis
python -m experiments.rescore_metrics results\metrics\combined_2026-09-13_22-38-31.json
python -m experiments.rescore_metrics results\metrics\baseline_rlm_2026-09-11_12-36-13.json
python -m experiments.rescore_metrics results\metrics\baseline_rsa_long_context_2026-09-11_12-40-30.json
```
Each prints which examples changed and the new accuracy. Paste that back and
we'll know the real picture instead of the strict-EM one.

### The two real (non-scoring) failures in this run

- **`long_50pct`: `APIStatusError` 413**, `"Requested 11668"` tokens against
  Groq's 8000 TPM cap. RLM's prompt to the model doesn't include the raw
  context directly (it's a REPL variable, referenced not inlined) -- but by
  turn 4-6, prior turns' REPL *output* (things the model printed while
  inspecting `context`) accumulate in the conversation history sent back to
  the model each turn. On an 8,000-word-tier example that's plausibly enough
  to blow the cap on a later root-model turn. I haven't confirmed this is the
  mechanism -- it's a plausible read of `nim_client.py`'s constraints plus
  RLM's turn-by-turn conversation growth, not something I traced line by
  line. Not fixing this blind; flagging it as the next thing to check if it
  recurs.
- **`long_25pct`: empty completion**, `extraction_failed: true`. Consistent
  with the GPT-OSS/Groq known quirk already documented in `Progress.md`
  (reasoning tokens eating the whole completion budget). Not new, not fixed
  by this session.

Neither of these is something to patch away quickly -- they're both
plausible, real constraints of running an 8,000-word context through a
free-tier low-token-budget model, and they'd affect `baseline_rlm` too on a
bad enough draw.

## On "showing combined is better"

I can fix what's broken so the combined condition actually runs and gets a
fair, matched comparison against both baselines. I can't make code changes
that guarantee the result comes out in favor of combined -- the current data
doesn't support any conclusion yet (0/7 with zero real proxy invocations
isn't evidence of anything except a bug), and `Phase2Changes.md` already
correctly commits you to reporting whatever the measured result is. If the
honest result ends up being "aggregation didn't help at this scale/budget,"
that's still a defensible thesis finding -- the RSA-long-context token-budget
result above is an example of exactly that kind of finding.
