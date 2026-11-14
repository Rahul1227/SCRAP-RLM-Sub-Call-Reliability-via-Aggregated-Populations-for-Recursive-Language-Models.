# Reliability and aggregation review — 2026-11-14

Read the Markdown history and dependency documentation before implementation.
Three subagents separately reviewed project history/integration, Groq fallback,
and aggregation. Existing working-tree changes were preserved. Historical
Markdown files describe earlier stages; this file records current behavior.

## Groq fallback

Previously, RLM root calls and the RLM baseline bypassed key rotation.
`src/rlm_client.py` now provides a project-owned BaseLM adapter with idempotent
runtime registration. Neither reference library was modified. Baseline root
and subcall token counters use separate namespaces because RLM's usage merge
otherwise overwrites counters for identical model names.

The client disables duplicate SDK retries. Authentication, billing, permanent
quota, unavailable-model and oversized-request errors try the next backend
immediately. Transient rate limits, network/server errors, capacity errors and
empty outputs receive bounded retries. Retry-After headers take precedence;
waits exceeding the budget switch backend or raise without retrying early.
Concurrent requests pin their backend to preserve failure attribution.

Groq documents [organization-wide limits](https://console.groq.com/docs/rate-limits)
and [HTTP error meanings](https://console.groq.com/docs/errors). Paid accounts
still have limits; three keys do not establish three separate organizations.

## Final aggregation

Method version: `evidence-consensus-v2`.

- The final single synthesis sees the entire current population.
- Original system instructions and conversation history survive synthesis
  without repeating the context in the added synthesis message.
- Voting preserves complete dates, names, signs, units and percentages.
- The consensus guard requires a strict majority: two of five or a tied half
  population cannot override synthesis.
- Empty answers cannot win. The synthesis prompt checks evidence and preserves
  the original answer format.

The default budget remains four logical completions. Retries add physical
attempts. The consensus guard can preserve a wrong majority; it is a heuristic.

## Validation

- All three configured Groq accounts independently returned exactly `OK` in
  live checks using `openai/gpt-oss-120b`, each using 76 prompt + 22 completion
  tokens. No account was deliberately exhausted.
- 40 regression tests passed, including SDK credential rotation over a mocked
  HTTP transport, concurrent attribution, retry behavior, aggregation selection
  and full RLM root/subcall routing over local sockets.
- A live four-call RSA run on `s_niah_real_short_10pct` returned `August 1944`,
  correct under strict exact match. All candidates agreed, so the smoke test
  ties the controls and establishes live operation only. Source:
  `results/metrics/baseline_rsa_long_context_2026-11-14_13-56-36.json`.

## Evidence and remaining evaluation

`experiments.compare_aggregation` reports paired wins/losses, strict exact match,
token F1 and an exact paired significance test. Substring containment is not
strict correctness. Failed runs without completed traces count as failures for
all methods and are identified explicitly.

The historical 11-item RSA run had final/majority strict EM 5/11 versus first
candidate 4/11, with five incomplete traces. One win and no losses gives
two-sided p=1.0; this does not establish a benefit beyond chance or majority
voting. See `results/metrics/historical_aggregation_comparison.json`.

The revised method needs fresh matched evaluation against RLM and RSA on the
same items. Keep decoding, model and scoring consistent and report failures,
cost and latency. Legacy `correct` still permits substring containment; use
the strict comparison report for the aggregation claim. Proxy counters track
completed logical calls rather than every retry. RSA word-count usage fields
remain estimates and must not be presented as billed token costs.
