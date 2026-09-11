# Improving Sub-Call Reliability in Recursive Language Models via Population-Based Self-Aggregation

Thesis MVP. Tests whether Recursive Language Model (RLM) sub-calls become more
reliable when each sub-call is routed through an RSA-style population
aggregation layer, instead of a single one-shot query.

```
RLM root call (depth 0)  ──────────────►  NVIDIA NIM directly
RLM sub-call  (depth 1)  ──────────────►  local proxy  ──► N candidates ──► T
                                                            aggregation rounds
                                                            ──► NVIDIA NIM
                                                            ──► 1 final answer
```

`rlm/` and `RSA/` are cloned reference libraries and are never modified. All
project code lives in `src/`, `experiments/`, `data/`, and `results/`. See
`PLAN.md` for the full design rationale and `Progress.md` for current status.

## Setup

```
conda create -n thesis-rlm python=3.11 -y
conda activate thesis-rlm
cd Thesis
pip install -r requirements.txt
pip install -e ./rlm
```

Copy `.env.example` to `.env` and fill in a real NVIDIA NIM API key from
build.nvidia.com. Never commit `.env`.

## Datasets

Two benchmarks, one per task type, since RLM's own paper (long-context QA)
and RSA's own paper (flat reasoning) test fundamentally different things:

- `data/aime_2025_subset.json` — the real AIME 2025 problem set (30 problems).
  Used by `run_baseline_rsa.py` and `run_ablation.py`, since these exercise
  the aggregator alone and don't need long context.
- `data/s_niah_subset.json` — a synthetic single-needle-in-a-haystack
  benchmark, generated (not downloaded) so it's copyright-free and scalable.
  Used by `run_baseline_rlm.py` and `run_combined.py`, since these need a
  task that actually forces RLM to recurse into sub-calls. Regenerate with:
  ```
  python -m src.niah_generator
  ```

## Running an experiment

Each script prints an estimated NIM call count before running, and refuses
to proceed past `LARGE_RUN_CALL_THRESHOLD` (default 10) unless
`CONFIRM_LARGE_RUN=yes` is set in `.env`. `MAX_EXAMPLES_PER_RUN` (default 3)
caps how many examples are used, so a fresh clone stays cheap to smoke-test.

```
python -m experiments.run_baseline_rlm
python -m experiments.run_baseline_rsa
python -m experiments.run_combined
python -m experiments.run_ablation
```

Raise `MAX_EXAMPLES_PER_RUN` and/or `CONFIRM_LARGE_RUN=yes` in `.env` once a
smoke-test run looks correct, before running the full benchmark.

Metrics from each run are written to `results/metrics/`; RLM's own logs go
to `results/logs/`.

## Project status

See `Progress.md` for exactly what's built, what's verified, and what's
still blocked.
