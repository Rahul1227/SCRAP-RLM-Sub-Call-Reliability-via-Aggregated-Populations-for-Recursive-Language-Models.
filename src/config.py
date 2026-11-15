import os
from typing import Any, Optional

from dotenv import load_dotenv

load_dotenv()

NIM_API_KEY = os.getenv("NVIDIA_NIM_API_KEY")
NIM_BASE_URL = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
NIM_MODEL_NAME = os.getenv("NIM_MODEL_NAME", "minimaxai/minimax-m3")
NIM_EXTRA_BODY: dict[str, Any] = {
    "chat_template_kwargs": {"thinking_mode": "disabled"},
}

# Groq: OpenAI-compatible endpoint, no separate SDK needed. openai/gpt-oss-120b
# and openai/gpt-oss-20b are the current plain (non-agentic) production models
# on the free tier -- avoid groq/compound and groq/compound-mini here, since
# those are agentic systems that can invoke web search/code execution on their
# own, which would confound the S-NIAH task and add large token overhead for
# no benefit to this project.
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_API_KEY2 = os.getenv("GROQ_API_KEY2")
GROQ_API_KEY3 = os.getenv("GROQ_API_KEY3")
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
GROQ_MODEL_NAME = os.getenv("GROQ_MODEL_NAME", "openai/gpt-oss-120b")
# GPT-OSS models on Groq default to "medium" reasoning, which burns hidden
# reasoning tokens even on trivial prompts. Left at the provider default here
# since lowering it trades accuracy for token savings -- tune via .env once
# real runs show whether that trade is worth it for this benchmark.
# Low leaves more of a free-tier completion budget for visible answers. It is
# an experiment-wide setting: do not change it for just one condition.
GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT", "low")

# Which provider NIMClient talks to by default. "groq" or "nim".
MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "groq").strip().lower()
ALLOW_CROSS_PROVIDER_FALLBACK = os.getenv("ALLOW_CROSS_PROVIDER_FALLBACK", "false").strip().lower() in {"1", "true", "yes"}

if MODEL_PROVIDER == "groq":
    ACTIVE_API_KEY = GROQ_API_KEY
    ACTIVE_BASE_URL = GROQ_BASE_URL
    ACTIVE_MODEL_NAME = GROQ_MODEL_NAME
    ACTIVE_EXTRA_BODY: Optional[dict[str, Any]] = {"reasoning_effort": GROQ_REASONING_EFFORT}
elif MODEL_PROVIDER == "nim":
    ACTIVE_API_KEY = NIM_API_KEY
    ACTIVE_BASE_URL = NIM_BASE_URL
    ACTIVE_MODEL_NAME = NIM_MODEL_NAME
    ACTIVE_EXTRA_BODY = NIM_EXTRA_BODY
else:
    raise ValueError(f"Unknown MODEL_PROVIDER {MODEL_PROVIDER!r}; expected 'groq' or 'nim'.")


def _fallback_backend(
    label: str,
    api_key: Optional[str],
    base_url: str,
    model_name: str,
    extra_body: Optional[dict[str, Any]],
) -> Optional[dict[str, Any]]:
    """Builds one failover backend entry, or None if its key isn't configured."""
    if not api_key:
        return None
    return {
        "label": label,
        "api_key": api_key,
        "base_url": base_url,
        "model_name": model_name,
        "extra_body": extra_body,
    }


# NIMClient (see src/nim_client.py) tries the active backend first, then any
# configured additional Groq keys, then the other provider. Entries with no
# API key are skipped and duplicate backends are de-duplicated.
_GROQ_EXTRA_BODY: Optional[dict[str, Any]] = {"reasoning_effort": GROQ_REASONING_EFFORT}
_ACTIVE_BACKEND = _fallback_backend("active", ACTIVE_API_KEY, ACTIVE_BASE_URL, ACTIVE_MODEL_NAME, ACTIVE_EXTRA_BODY)
_FALLBACK_PRIORITY: list[Optional[dict[str, Any]]] = [
    _ACTIVE_BACKEND,
    _fallback_backend("groq", GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL_NAME, _GROQ_EXTRA_BODY),
    _fallback_backend("groq-2", GROQ_API_KEY2, GROQ_BASE_URL, GROQ_MODEL_NAME, _GROQ_EXTRA_BODY),
    _fallback_backend("groq-3", GROQ_API_KEY3, GROQ_BASE_URL, GROQ_MODEL_NAME, _GROQ_EXTRA_BODY),
    _fallback_backend("nim", NIM_API_KEY, NIM_BASE_URL, NIM_MODEL_NAME, NIM_EXTRA_BODY),
]


def _dedupe_backends(backends: list[Optional[dict[str, Any]]]) -> list[dict[str, Any]]:
    seen: set[tuple[Optional[str], str]] = set()
    result: list[dict[str, Any]] = []
    for backend in backends:
        if backend is None:
            continue
        marker = (backend["api_key"], backend["base_url"])
        if marker in seen:
            continue
        seen.add(marker)
        result.append(backend)
    return result


FALLBACK_CHAIN: list[dict[str, Any]] = _dedupe_backends(_FALLBACK_PRIORITY)
if not ALLOW_CROSS_PROVIDER_FALLBACK:
    FALLBACK_CHAIN = [
        backend for backend in FALLBACK_CHAIN
        if backend["base_url"] == ACTIVE_BASE_URL and backend["model_name"] == ACTIVE_MODEL_NAME
    ]

if not FALLBACK_CHAIN:
    raise ValueError(
        "No API key configured for any provider. Set at least GROQ_API_KEY, "
        "GROQ_API_KEY2, GROQ_API_KEY3, or NVIDIA_NIM_API_KEY in .env."
    )

NIM_MAX_CONCURRENCY = int(os.getenv("NIM_MAX_CONCURRENCY", "1"))
NIM_MIN_REQUEST_INTERVAL_SECONDS = float(os.getenv("NIM_MIN_REQUEST_INTERVAL_SECONDS", "5.0"))
NIM_MAX_RETRIES = int(os.getenv("NIM_MAX_RETRIES", "8"))
NIM_INITIAL_BACKOFF_SECONDS = float(os.getenv("NIM_INITIAL_BACKOFF_SECONDS", "2.0"))
NIM_BACKOFF_MULTIPLIER = float(os.getenv("NIM_BACKOFF_MULTIPLIER", "2.0"))
NIM_MAX_BACKOFF_SECONDS = float(os.getenv("NIM_MAX_BACKOFF_SECONDS", "120.0"))

# Reasoning models (GPT-OSS on Groq) can spend their whole output budget on
# hidden reasoning and never emit a final answer on hard problems, returning
# empty message content with finish_reason="length". But Groq's free tier also
# caps openai/gpt-oss-120b at 8,000 tokens per minute per org, counting prompt
# + max_completion_tokens together against a SINGLE request -- so this can't
# just be raised freely; it has to fit under that ceiling with real headroom
# for the prompt itself (larger in later aggregation rounds, which concatenate
# multiple full candidate answers). Kept modest here for that reason.
MODEL_MAX_COMPLETION_TOKENS = int(os.getenv("MODEL_MAX_COMPLETION_TOKENS", "1000"))
# Bound request growth without silently truncating evidence. This is an
# operational character limit, not a claim about the provider's tokenizer.
MODEL_MAX_INPUT_CHARACTERS = int(os.getenv("MODEL_MAX_INPUT_CHARACTERS", "16000"))
# Optional conservative bound for byte-level tokenizers: UTF-8 content bytes,
# 64 framing tokens per message, and the full reserved completion allowance.
# Zero preserves historical profiles. The multibench profile uses 7600 < 8000.
MODEL_MAX_REQUEST_TOKEN_BOUND = int(os.getenv("MODEL_MAX_REQUEST_TOKEN_BOUND", "0"))

# Free-tier default: three independent candidates plus one synthesis call.
# This is deliberately smaller than the original N=4,T=2 configuration
# (12 upstream calls per proxy request), but still permits disagreement to be
# corrected by an RSA-style aggregation step.
POPULATION_SIZE = int(os.getenv("POPULATION_SIZE", "3"))
AGGREGATION_K = int(os.getenv("AGGREGATION_K", "2"))
NUM_ROUNDS = int(os.getenv("NUM_ROUNDS", "1"))
AGGREGATION_OUTPUTS_PER_ROUND = int(os.getenv("AGGREGATION_OUTPUTS_PER_ROUND", "1"))
AGGREGATION_TEMPERATURE = float(os.getenv("AGGREGATION_TEMPERATURE", "0.7"))
AGGREGATION_SEED = int(os.getenv("AGGREGATION_SEED", "7"))
CONSENSUS_GUARD_MIN_VOTES = int(os.getenv("CONSENSUS_GUARD_MIN_VOTES", "2"))

PROXY_HOST = os.getenv("PROXY_HOST", "127.0.0.1")
PROXY_PORT = int(os.getenv("PROXY_PORT", "8000"))
PROXY_BASE_URL = os.getenv("PROXY_BASE_URL", f"http://{PROXY_HOST}:{PROXY_PORT}/v1")
PROXY_API_KEY = os.getenv("PROXY_API_KEY", "unused")

# Legacy 3-example smoke-test file. Kept only for quick manual sanity checks;
# the real experiment scripts load SNIAH_BENCHMARK_PATH or AIME_BENCHMARK_PATH.
BENCHMARK_PATH = os.getenv("BENCHMARK_PATH", "data/benchmark_subset.json")

# Long-context benchmark used by run_baseline_rlm.py and run_combined.py.
# Real-text version (real_niah_generator.py): embeds real SQuAD question-answer
# pairs in a padded haystack, following RULER's (Hsieh et al., COLM 2024) "QA"
# task category. This replaced the synthetic templated-needle version
# (niah_generator.py) after testing showed RLM solves a templated needle with
# a single zero-cost regex inside its own REPL sandbox regardless of haystack
# size -- see README.md. Generate with: python -m src.real_niah_generator
SNIAH_BENCHMARK_PATH = os.getenv("SNIAH_BENCHMARK_PATH", "data/s_niah_real_subset.json")

# Flat reasoning benchmark (RSA's own AIME-25 task) -- used by run_baseline_rsa.py
# and run_ablation.py, since these test the aggregator alone with no long context.
AIME_BENCHMARK_PATH = os.getenv("AIME_BENCHMARK_PATH", "data/aime_2025_subset.json")

# Keep a safety cap for testing a handful of examples before
# burning rate-limit budget on the full set. 0 means no cap (use every example
# in the selected benchmark file).
MAX_EXAMPLES_PER_RUN = int(os.getenv("MAX_EXAMPLES_PER_RUN", "3"))

# Confirm before any run expected to cost more than
# ~10 API calls. Scripts print an estimate and refuse to proceed past this
# threshold unless the person explicitly opts in.
CONFIRM_LARGE_RUN = os.getenv("CONFIRM_LARGE_RUN", "").strip().lower() in {"1", "true", "yes"}
LARGE_RUN_CALL_THRESHOLD = int(os.getenv("LARGE_RUN_CALL_THRESHOLD", "10"))

RESULTS_LOG_DIR = os.getenv("RESULTS_LOG_DIR", "results/logs")
RESULTS_METRICS_DIR = os.getenv("RESULTS_METRICS_DIR", "results/metrics")
# 3 was too tight: on a real run, RLM ran out of turns on 2 of 3 examples
# before ever calling answer["ready"]=True, leaving stray leftover code as the
# recorded "answer" instead of a real one. Raised to give it room to actually
# commit an answer once it decides it has one.
RLM_MAX_ITERATIONS = int(os.getenv("RLM_MAX_ITERATIONS", "6"))
RLM_MAX_DEPTH = int(os.getenv("RLM_MAX_DEPTH", "2"))
RLM_MAX_CONCURRENT_SUBCALLS = int(os.getenv("RLM_MAX_CONCURRENT_SUBCALLS", "1"))
ABLATION_POPULATION_SIZES = [
    int(value)
    for value in os.getenv("ABLATION_POPULATION_SIZES", "2,4").split(",")
    if value.strip()
]
