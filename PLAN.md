# PLAN.md

## Improving Sub-Call Reliability in Recursive Language Models via Population-Based Self-Aggregation

Thesis MVP plan. Scope is intentionally small — placement is the priority, this needs to be a working, defensible prototype, not a publishable research system.

---

## 1. What we are actually building

RLM decomposes a long context and makes recursive sub-LM calls to answer pieces of it. Each sub-call is a single LM query, and RLM's own numbers show these sub-calls fail to produce a parseable final answer ~16% of the time.

RSA replaces a single LM query with a population of candidate answers that get aggregated across several rounds, which tends to produce more reliable answers than one-shot generation.

**Our contribution**: replace RLM's single sub-call with an RSA-style population-aggregation call, without touching either library's source code. We do this with a small proxy server sitting between RLM and the model API.

```
RLM root call (depth 0)  ──────────────►  NVIDIA NIM directly
RLM sub-call  (depth 1)  ──────────────►  our local proxy  ──► N candidates ──► T aggregation
                                                                 rounds ──► NVIDIA NIM ──► 1 final answer
```

RLM only ever sees an OpenAI-style `/v1/chat/completions` response. It has no idea aggregation happened underneath. This works because:

- RLM's `OpenAIClient` (`rlm/clients/openai.py`) already accepts an arbitrary `base_url` — confirmed by reading the code, no patch needed.
- RLM's constructor already supports routing depth-1 sub-calls to a separate backend via `other_backends` / `other_backend_kwargs` — also confirmed by reading `rlm/core/rlm.py`.

So the root/sub-call split we need is a built-in RLM feature, not something we have to build ourselves.

---

## 2. Confirmed facts about the two repos (from actually reading the code, not assuming)

**RLM (`github.com/alexzhang13/rlm`)**
- Pure Python package, inference-time only, no GPU needed.
- `rlm/core/lm_handler.py` → `LMRequestHandler._handle_single` / `_handle_batched` is where every sub-LM call physically happens.
- `rlm/clients/openai.py` → `OpenAIClient` works with any OpenAI-compatible endpoint, `base_url` is a constructor arg.
- `examples/quickstart.py` is a working reference for the call pattern we'll copy.

**RSA (`github.com/HyperPotatoNeo/RSA`)**
- `eval_loop.py` imports `vllm` directly and expects a locally-served model. Not usable as-is with an API-only setup like NIM.
- `rewards/math.py` has reusable, non-GPU answer-scoring code (boxed-answer extraction, math equivalence checking) — worth importing directly for our scoring step.
- The aggregation *algorithm itself* (population size N, aggregation batch size K, T rounds) is simple enough to reimplement in ~50-80 lines against any chat completions API. We are not missing anything by not running their script directly.

**Correction to earlier assumption**: don't plan to `pip install` or directly invoke RSA's `eval_loop.py`. Treat the RSA repo as a reference/citation source (algorithm description, scoring utilities), not a runnable dependency.

---

## 3. Folder structure

```
Thesis/
├── rlm/                        # cloned, untouched — read-only reference
├── RSA/                        # cloned, untouched — reference for scoring utils only
├── src/
│   ├── __init__.py
│   ├── config.py                # model names, NIM base_url, aggregation hyperparams (N, K, T)
│   ├── nim_client.py             # thin wrapper around NIM's OpenAI-compatible API: throttling + retry
│   ├── aggregator.py             # the RSA population-aggregation loop, reimplemented
│   ├── proxy_server.py           # local OpenAI-compatible server; RLM's sub-calls hit this
│   ├── prompts.py                # aggregation prompt template (adapted from RSA paper §3)
│   └── scoring.py                # answer extraction + correctness check (imports RSA/rewards/math.py)
├── experiments/
│   ├── run_baseline_rlm.py       # RLM alone, no aggregation, straight to NIM
│   ├── run_baseline_rsa.py       # RSA alone, flat (non-recursive) task, no RLM
│   ├── run_combined.py           # RLM + proxy (our method)
│   └── run_ablation.py           # sweep population size / rounds
├── data/
│   └── benchmark_subset.json     # 20-50 hand-picked examples, fixed across all runs
├── results/
│   ├── logs/                     # raw RLM logs (RLMLogger already supports this)
│   └── metrics/                  # per-run JSON: accuracy, tokens, latency, failure rate
├── report/                       # LaTeX writeup, builds on seminar report
├── .env.example
├── requirements.txt
├── README.md
└── PLAN.md
```

---

## 4. Setup checklist

- [ ] Create NVIDIA NIM account at build.nvidia.com, generate `nvapi-` key
- [ ] Pick one Nemotron model available on NIM, confirm it's reachable with a raw `curl`/`requests` call before writing any project code
- [ ] `pip install -e ./rlm` from the cloned repo (or add to requirements as editable) — do **not** copy RLM's source into `src/`
- [ ] Confirm `RLM(backend="openai", backend_kwargs={"base_url": NIM_URL, "api_key": ..., "model_name": ...})` runs successfully on the `quickstart.py` example, pointed at NIM instead of OpenAI
- [ ] Write `.env.example` with `NVIDIA_NIM_API_KEY`, `NVIDIA_NIM_BASE_URL`, `NIM_MODEL_NAME`

Estimated: 4-6 hours. Most of this is waiting on account verification and fixing the first real API call, not writing code.

---

## 5. Build order

### Phase A — NIM client with throttling (`src/nim_client.py`)
NIM's free tier is rate-limited (~40 requests/min, best-effort). RSA-style aggregation multiplies call volume fast (N candidates × T rounds per sub-call). This needs to exist before anything else, or every later phase will randomly fail on 429s.
- Wrap `openai.OpenAI(base_url=NIM_URL)` client
- Add retry with exponential backoff on rate-limit errors
- Add a simple concurrency cap so we don't fire more requests than the limit allows

### Phase B — Aggregator (`src/aggregator.py`)
The actual RSA algorithm, reimplemented:
1. Generate N candidate answers to the prompt (parallel calls through `nim_client`)
2. For T rounds: sample K candidates at a time, ask the model to aggregate them into one improved answer, producing a new population
3. Return the final population's best/majority answer

Keep N, K, T small for the MVP (e.g. N=4, K=2, T=2) — this is a knob to test in the ablation, not something to over-tune upfront.

### Phase C — Proxy server (`src/proxy_server.py`)
- Minimal FastAPI/Flask app exposing `POST /v1/chat/completions`
- On each request: extract the prompt, run it through `aggregator.py`, return a response shaped like a real OpenAI chat completion (so RLM's existing parsing code doesn't need to change)
- Run this locally on a fixed port before launching any combined experiment

### Phase D — Wire it into RLM (`experiments/run_combined.py`)
```python
rlm = RLM(
    backend="openai",
    backend_kwargs={"base_url": NIM_URL, "api_key": NIM_KEY, "model_name": MODEL},
    other_backends=["openai"],
    other_backend_kwargs=[{"base_url": "http://127.0.0.1:8000/v1", "api_key": "unused", "model_name": MODEL}],
    environment="local",
)
```
Root call → NIM directly. Sub-calls (depth 1) → our proxy → aggregation → NIM.

### Phase E — Baselines
- `run_baseline_rlm.py`: same RLM setup, no `other_backends`, everything goes straight to NIM. This isolates what aggregation adds.
- `run_baseline_rsa.py`: aggregator run directly on flat (non-recursive) questions, no RLM involved. Confirms the aggregator itself works and gives you an RSA-alone reference point.

### Phase F — Scoring (`src/scoring.py`)
Import and adapt `RSA/rewards/math.py`'s boxed-answer extraction and equivalence check if the benchmark is math-based. Add a simple parser for whatever final-answer format your chosen benchmark uses otherwise.

### Phase G — Metrics + evaluation runs
Per run, log:
- accuracy (exact match / equivalence, per `scoring.py`)
- tokens per query (input + output, split root vs sub-call — RLM's `UsageSummary` already tracks this)
- answer-extraction failure rate (how often no parseable final answer came back)
- wall-clock latency per query

Run all three conditions (baseline RLM, baseline RSA, combined) on the same fixed 20-50 example subset, same model, logged the same way.

### Phase H — Ablation
One sweep, e.g. population size 2 vs 4, holding everything else fixed. Enough to show the result isn't a fluke of one setting.

### Phase I — Writeup
Build on the seminar report. Related work section should explicitly position against "Recursive Language Models Meet Uncertainty" (Alizadeh et al., Apple) — same reliability gap, different mechanism (their self-reflective search vs our population aggregation).

---

## 6. Coding conventions for this project

- Comments only where the "why," not the "what," needs explaining. Start comments with a verb: `# Throttling requests to stay under NIM's rate limit`, `# Extracting boxed answer from raw model output`.
- No comments on obvious lines (`x = x + 1  # increment x` — never this).
- Functions kept short and single-purpose, matching normal student project style — no premature abstraction, no config frameworks, no plugin systems. Plain functions and a couple of small classes where state genuinely needs to persist (the NIM client, the aggregator).
- Type hints on function signatures, since RLM's own codebase uses them consistently and it makes debugging the integration easier.
- No error-swallowing — if a NIM call fails after retries, let it fail loudly and log it, don't silently return an empty string (this would quietly corrupt your failure-rate metric).
- One `config.py` for all tunable values (N, K, T, model name, base URLs) — nothing hardcoded inside the logic files.

---

## 7. Known risks

- **Rate limits will slow iteration more than the coding will.** Budget real wall-clock days for the eval runs, not just coding hours.
- **NIM model choice affects absolute numbers** — Nemotron isn't what either paper benchmarked with, so don't compare your accuracy numbers to the papers' published tables. Only compare across your own three conditions, same model, same subset.
- **Combined method cost multiplies fast** (N × T extra calls per sub-call, on top of RLM's own recursive calls). Test the full pipeline on 2-3 examples before running the full 20-50 example set, to catch bugs before burning rate-limit budget.

---

## 8. Open decisions to make before coding starts

- [ ] Which NIM model exactly (needs to be picked and confirmed reachable)
- [ ] Which benchmark: a long-context QA set for RLM's context-rot angle, or a reasoning benchmark (math/AIME-style) for RSA's angle — this affects `scoring.py` and how the story is framed in the writeup
- [ ] Final N, K, T for the main run vs. the ablation sweep

---

## 9. Environment & model configuration

Actual API keys and model settings are not hardcoded anywhere in `src/`. They live in two places:

- **`.env`** (root folder, gitignored, never committed) — holds the real secret:
  ```
  NVIDIA_NIM_API_KEY=nvapi-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
  ```
- **`src/config.py`** — holds everything non-secret, loaded via `python-dotenv`:
  ```python
  import os
  from dotenv import load_dotenv

  load_dotenv()

  NIM_API_KEY = os.getenv("NVIDIA_NIM_API_KEY")
  NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
  NIM_MODEL_NAME = "minimaxai/minimax-m3"
  NIM_EXTRA_BODY = {"chat_template_kwargs": {"thinking_mode": "disabled"}}

  # RSA aggregation hyperparameters
  POPULATION_SIZE = 4    # N
  AGGREGATION_K = 2      # candidates sampled per aggregation step
  NUM_ROUNDS = 2          # T
  ```

`.env.example` (committed, no real key) documents the required variable so the project is reproducible without exposing the key:
```
NVIDIA_NIM_API_KEY=nvapi-your-key-here
```

Note: an earlier key was pasted into a chat conversation and into this file, and must be treated as compromised. It has been scrubbed from this file; rotate it at build.nvidia.com if that hasn't been done yet, and only ever put a real key in `.env`, never in code, PLAN.md, or commit history.