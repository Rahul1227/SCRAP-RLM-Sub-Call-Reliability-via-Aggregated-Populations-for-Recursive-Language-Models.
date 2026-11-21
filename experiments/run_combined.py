import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src import config
from src import inference_accounting
from src.scoring import score_answer

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    require_rlm_runtime()
    add_rlm_to_path()

    from rlm.logger import RLMLogger
    from src.verification_protocol import VerificationProtocol, VerifiedRLM

    examples = load_long_context_examples()
    confirm_or_exit_rlm_run("combined", len(examples))
    reset_proxy_metrics()

    logger = RLMLogger(log_dir=config.RESULTS_LOG_DIR, file_name="combined_rlm_proxy")
    predictions: list[str] = []
    usages: list[dict[str, Any]] = []
    extra_fields: list[dict[str, Any]] = []
    run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_config = build_rlm_run_config()

    for i, example in enumerate(examples, start=1):
        print(f"\nExample {i}/{len(examples)}: {example['id']}")
        protocol = VerificationProtocol(example["question"], example["context"])
        rlm = VerifiedRLM(
            protocol=protocol,
            backend="thesis_fallback",
            backend_kwargs=root_backend_kwargs(),
            other_backends=["openai"],
            other_backend_kwargs=[proxy_backend_kwargs()],
            max_depth=config.RLM_MAX_DEPTH,
            max_iterations=config.RLM_MAX_ITERATIONS,
            max_concurrent_subcalls=config.RLM_MAX_CONCURRENT_SUBCALLS,
            sub_sampling_args=subcall_sampling_args(),
            custom_system_prompt=verification_system_prompt(),
            orchestrator=False,
            logger=logger,
            verbose=True,
        )

        inference_accounting.reset()
        started = time.monotonic()
        try:
            result = rlm.completion(build_prompt(example), root_prompt=build_root_prompt(example))
            predictions.append(result.response)
            usages.append(result.usage_summary.to_dict())
            extra_fields.append(
                {
                    "elapsed_seconds": time.monotonic() - started,
                    "rlm_recorded_subcalls": count_recorded_subcalls(result.metadata),
                    **protocol.audit(),
                    **proxy_metrics(),
                }
            )
        except Exception as exc:
            print(f"  FAILED: {type(exc).__name__}: {exc}")
            predictions.append(ERROR_PLACEHOLDER)
            usages.append({"model_usage_summaries": {}})
            extra_fields.append(
                {
                    "elapsed_seconds": time.monotonic() - started,
                    # Persisted, not just printed -- a crash message that only
                    # goes to stdout is lost the moment the terminal scrolls or
                    # the run is unattended. This is exactly what happened on
                    # the 2026-09-11 12:55 combined run: every example failed
                    # with proxy_requests staying at 0, and there was no saved
                    # record of why.
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                    **protocol.audit(),
                    **proxy_metrics(),
                }
            )

        extra_fields[-1]["direct_inference"] = inference_accounting.snapshot()

        # Save after every example, not just at the end -- RLM runs are the
        # most expensive per example, so a crash on example N shouldn't cost
        # the calls already spent on examples 1..N-1.
        run_so_far = build_run_output(
            "combined", examples[:i], predictions, usages, run_config, extra_fields
        )
        write_metrics("combined", run_so_far, timestamp=run_timestamp)

    print(json.dumps(run_so_far, indent=2))


def build_rlm_run_config() -> dict[str, Any]:
    from src.aggregator import AGGREGATION_METHOD_VERSION

    return {
        **benchmark_run_metadata(),
        "aggregation_method_version": AGGREGATION_METHOD_VERSION,
        "method_version": "evidence-verified-rlm-v2",
        "verification_protocol": "evidence-verified-rlm-v2",
        "evidence_max_characters": 8000,
        "verification_fallback": "budget_checked_full_context",
        "evidence_policy": "full_context_when_budget_fits",
        "root_temperature": 0.0,
        "compact_root_action": "verify_context_without_initial_exploration",
        "root_backend": "thesis_fallback",
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "max_completion_tokens": config.MODEL_MAX_COMPLETION_TOKENS,
        "max_input_characters": config.MODEL_MAX_INPUT_CHARACTERS,
        "max_request_token_bound": config.MODEL_MAX_REQUEST_TOKEN_BOUND,
        "allow_cross_provider_fallback": config.ALLOW_CROSS_PROVIDER_FALLBACK,
        "fallback_backends": [
            {"label": backend["label"], "model": backend["model_name"]}
            for backend in config.FALLBACK_CHAIN
        ],
        "reasoning_effort": config.ACTIVE_EXTRA_BODY.get("reasoning_effort")
        if config.ACTIVE_EXTRA_BODY
        else None,
        "rlm_max_iterations": config.RLM_MAX_ITERATIONS,
        "rlm_max_depth": config.RLM_MAX_DEPTH,
        "rlm_max_concurrent_subcalls": config.RLM_MAX_CONCURRENT_SUBCALLS,
        "population_size": config.POPULATION_SIZE,
        "aggregation_k": config.AGGREGATION_K,
        "num_rounds": config.NUM_ROUNDS,
        "aggregation_outputs_per_round": config.AGGREGATION_OUTPUTS_PER_ROUND,
        "aggregation_temperature": config.AGGREGATION_TEMPERATURE,
        "aggregation_seed": config.AGGREGATION_SEED,
        "consensus_guard_min_votes": config.CONSENSUS_GUARD_MIN_VOTES,
    }


def benchmark_run_metadata() -> dict[str, Any]:
    from src.qa_metrics import SCORING_VERSION

    return {
        "benchmark_path": config.SNIAH_BENCHMARK_PATH,
        "benchmark_sha256": hashlib.sha256(Path(config.SNIAH_BENCHMARK_PATH).read_bytes()).hexdigest(),
        "scoring_version": SCORING_VERSION,
        "max_input_characters": config.MODEL_MAX_INPUT_CHARACTERS,
        "max_request_token_bound": config.MODEL_MAX_REQUEST_TOKEN_BOUND,
        "allow_cross_provider_fallback": config.ALLOW_CROSS_PROVIDER_FALLBACK,
    }


def require_rlm_runtime() -> None:
    if sys.version_info < (3, 11):
        raise RuntimeError("RLM requires Python 3.11 or newer in this cloned version.")
    # Support Rich's Unicode output when Windows redirects stdout as cp1252.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def add_rlm_to_path() -> None:
    rlm_path = Path(__file__).resolve().parents[1] / "rlm"
    sys.path.insert(0, str(rlm_path))
    from src.rlm_client import register_fallback_backend

    register_fallback_backend()


def load_long_context_examples() -> list[dict[str, Any]]:
    """Load the shared context/question benchmark, including compact suites."""
    return _load_examples(config.SNIAH_BENCHMARK_PATH)


def load_flat_examples() -> list[dict[str, Any]]:
    """AIME-2025 examples: flat reasoning, no context, no reason for RLM to recurse."""
    return _load_examples(config.AIME_BENCHMARK_PATH)


def _load_examples(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as file:
        examples = json.load(file)
    limit = config.MAX_EXAMPLES_PER_RUN
    if limit <= 0 or limit >= len(examples):
        return examples

    # Spread the cap evenly across the file instead of taking a plain prefix.
    # s_niah_subset.json is ordered short -> medium -> long; a prefix slice
    # only ever samples the shortest (easiest) tier, which fits comfortably in
    # RLM's own context and never forces it to actually recurse into
    # sub-calls -- confirmed empirically (see chat this came from: a real run
    # on examples[:3] showed zero rlm_calls across all three examples).
    step = len(examples) / limit
    indices = sorted({int(i * step) for i in range(limit)})
    return [examples[i] for i in indices]


def confirm_or_exit_rlm_run(condition: str, num_examples: int) -> None:
    """RLM's own recursive sub-calls make the exact call count unknowable ahead of
    time, so this only gives a conservative lower bound (root call + at least one
    sub-call per example) and asks for explicit opt-in past the configured threshold."""
    # The protocol requires one depth-1 verification call. In the combined
    # condition that one proxy request expands to N + outputs_per_round*T
    # upstream calls; in the direct-RLM baseline it remains one call.
    if condition == "combined":
        verification_calls = config.POPULATION_SIZE + (
            config.AGGREGATION_OUTPUTS_PER_ROUND * config.NUM_ROUNDS
        )
    else:
        verification_calls = 1
    lower_bound_estimate = num_examples * (1 + verification_calls)
    print(
        f"[{condition}] Running RLM over {num_examples} example(s). "
        f"At least ~{lower_bound_estimate} {config.MODEL_PROVIDER} calls expected under "
        f"the required verification protocol (1 root + {verification_calls} verification calls per "
        "example); extra RLM iterations may add more."
    )
    _enforce_confirmation(condition, lower_bound_estimate)


def confirm_or_exit_aggregator_run(condition: str, num_examples: int) -> None:
    """The aggregator's call count is deterministic: N initial candidates plus
    N calls per aggregation round, times T rounds, per example."""
    calls_per_example = config.POPULATION_SIZE + (
        config.AGGREGATION_OUTPUTS_PER_ROUND * config.NUM_ROUNDS
    )
    estimate = calls_per_example * num_examples
    print(
        f"[{condition}] Running the aggregator over {num_examples} example(s) at "
        f"N={config.POPULATION_SIZE}, T={config.NUM_ROUNDS}: exactly {estimate} "
        f"{config.MODEL_PROVIDER} calls."
    )
    _enforce_confirmation(condition, estimate)


def _enforce_confirmation(condition: str, estimate: int) -> None:
    if estimate <= config.LARGE_RUN_CALL_THRESHOLD or config.CONFIRM_LARGE_RUN:
        return
    print(
        f"[{condition}] This exceeds the project's {config.LARGE_RUN_CALL_THRESHOLD}-call "
        "confirmation threshold (see README.md configuration reference). Set CONFIRM_LARGE_RUN=yes in "
        ".env to proceed, or lower MAX_EXAMPLES_PER_RUN / POPULATION_SIZE / NUM_ROUNDS first."
    )
    sys.exit(1)


def root_backend_kwargs() -> dict[str, Any]:
    """Route root and mirrored baseline sub-calls through the same failover chain."""
    return {
        "model_name": config.ACTIVE_MODEL_NAME,
        "sampling_args": {"max_completion_tokens": config.MODEL_MAX_COMPLETION_TOKENS, "temperature": 0.0},
    }


def proxy_backend_kwargs() -> dict[str, Any]:
    return {
        "base_url": config.PROXY_BASE_URL,
        "api_key": config.PROXY_API_KEY,
        "max_retries": 0,
        # Distinct from the root model name so RLM's own usage tracking
        # separates direct root-model calls from proxy-aggregated sub-calls in
        # result.usage_summary -- purely a label for that purpose. The proxy
        # always runs config.ACTIVE_MODEL_NAME internally regardless of what
        # name it's asked for; it just echoes back whatever it's given.
        "model_name": f"{config.ACTIVE_MODEL_NAME}-via-aggregator",
    }


def direct_subcall_backend_kwargs() -> dict[str, Any]:
    """Keep root and direct sub-call usage distinct in RLM's dictionary merge."""
    return {
        **root_backend_kwargs(),
        "model_name": f"{config.ACTIVE_MODEL_NAME}-direct-subcall",
        "usage_namespace": ":direct-subcall",
    }


def subcall_sampling_args() -> dict[str, float]:
    """Match direct-RLM sub-call sampling to RSA candidate sampling."""
    return {"temperature": config.AGGREGATION_TEMPERATURE}


def verification_system_prompt() -> str:
    """Use the same enforceable retrieval protocol for both RLM conditions."""
    return (
        "You are a retrieval orchestrator working in a Python REPL. The variable context "
        "contains the complete source text. The user question is supplied explicitly in "
        "the root prompt. Answer that question; never ask the user to provide it again.\n"
        "The context variable is already available directly. If len(context) <= 8000, "
        "no initial printing, inspection or exploration is needed. Your first action "
        "for that compact context must be exactly this executable block:\n"
        "```repl\nverify(context)\n```\n"
        "Return executable Python only, inside ```repl blocks. Locate relevant evidence "
        "with Python string searches or regular expressions. Avoid printing the entire "
        "context; print only concise relevant snippets if needed.\n"
        "Prefer verify(context) whenever the complete context fits the 8000-character "
        "evidence budget. Preserve the full source's relationships and qualifiers; reduce "
        "evidence only when needed to fit that budget. For longer contexts, call "
        "verify(passage) with a complete relevant paragraph copied verbatim, or "
        "verify([passage1, passage2]) for multiple complete paragraphs. Never provide "
        "an isolated answer word or phrase as evidence. The tool injects the original "
        "question and returns the final answer. Evidence must total at most 8000 "
        "characters. "
        "The environment completes immediately after successful verification. Do not use "
        "llm_query, llm_query_batched or rlm_query; verification is the only sub-call route. "
        "Do not invent passages, answer from memory, or rewrite the verifier's answer."
    )


def build_prompt(example: dict[str, str]) -> str:
    """Keep the source context separate from the always-visible question."""
    return example["context"]


def build_root_prompt(example: dict[str, str]) -> str:
    return (
        f"Question: {example['question']}\n"
        "The complete context is already in the REPL variable context. If len(context) "
        "<= 8000, your first action is ```repl\nverify(context)\n``` without initial "
        "printing or exploration. "
        "Find the evidence in the REPL context and call verify(passage). "
        "Prefer verify(context) if len(context) <= 8000; reduce the source only when "
        "necessary for that evidence budget, preserving complete relevant paragraphs. "
        "Never pass an isolated answer span. Use only source evidence and preserve "
        "the requested specificity, date or quantity."
    )


def build_direct_long_context_prompt(example: dict[str, str]) -> str:
    """Task text shared with the non-RLM RSA-alone condition."""
    return (
        "Use the context to answer the question. Return only the final answer.\n\n"
        f"Context:\n{example['context']}\n\n"
        f"Question:\n{example['question']}"
    )


def proxy_metrics() -> dict[str, Any]:
    """Read proxy-only work counters after a sequential combined example."""
    try:
        response = requests.get(f"{proxy_control_base_url()}/metrics", timeout=5)
        response.raise_for_status()
        return {f"proxy_{key}": value for key, value in response.json().items()}
    except requests.RequestException as exc:
        # The RLM call has already completed. Preserve that result but make a
        # missing audit trail explicit instead of inventing proxy usage.
        return {"proxy_metrics_error": str(exc)}


def reset_proxy_metrics() -> None:
    try:
        response = requests.post(f"{proxy_control_base_url()}/metrics/reset", timeout=5)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Combined evaluation needs a running aggregation proxy at {config.PROXY_BASE_URL}. "
            "Start it with `python -m src.proxy_server` before running this script."
        ) from exc


def proxy_control_base_url() -> str:
    """Control routes live at the proxy root, not beneath OpenAI's /v1 path."""
    return config.PROXY_BASE_URL.rstrip("/").removesuffix("/v1")


def count_recorded_subcalls(metadata: Optional[dict[str, Any]]) -> int:
    """Count RLM's recorded llm_query/rlm_query calls from its trajectory."""
    if not metadata:
        return 0

    def count_calls(value: Any) -> int:
        if isinstance(value, dict):
            nested = sum(count_calls(item) for item in value.values())
            calls = value.get("rlm_calls")
            return nested + (len(calls) if isinstance(calls, list) else 0)
        if isinstance(value, list):
            return sum(count_calls(item) for item in value)
        return 0

    return count_calls(metadata.get("iterations", []))


def build_prompt_flat(example: dict[str, str]) -> str:
    """For flat (AIME) examples: no context, just the problem."""
    return (
        "Solve the following problem. Show your work, then give the final answer "
        "on its own line in the exact form: Final answer: <value>.\n\n"
        f"Problem:\n{example['question']}"
    )


def build_run_output(
    condition: str,
    examples: list[dict[str, Any]],
    predictions: list[str],
    usages: list[dict[str, Any]],
    run_config: Optional[dict[str, Any]] = None,
    extra_fields: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    # Carried through from the source dataset when present, so later analysis
    # can group/plot by them without re-joining against the original JSON --
    # e.g. accuracy vs. context length or needle depth (S-NIAH), or AIME-I vs
    # AIME-II ("source"). Harmless no-op for datasets that don't have a field.
    PASSTHROUGH_FIELDS = (
        "context_words",
        "context_utf8_bytes",
        "dataset_family",
        "depth_fraction",
        "actual_depth_fraction",
        "nominal_context_words",
        "difficulty",
        "needle_depth_fraction",
        "source_title",
        "source",
        "task_type",
        "answer_aliases",
        "answer_type",
        "dataset_split",
        "split",
        "benchmark_version",
        "context_sha256",
        "source_qa_id",
    )

    per_example = []
    correct_count = 0
    failed_count = 0

    for idx, (example, prediction) in enumerate(zip(examples, predictions)):
        score = score_answer(prediction, example["answer"])
        correct_count += int(score["correct"])
        execution_failed = prediction == ERROR_PLACEHOLDER or bool(
            extra_fields and idx < len(extra_fields) and extra_fields[idx].get("error_type")
        )
        failed_count += int(score["extraction_failed"] or execution_failed)
        record = {
            "id": example["id"],
            "question": example["question"],
            "answer": example["answer"],
            "prediction": prediction,
            **score,
            "execution_failed": execution_failed,
            "usage": usages[idx] if idx < len(usages) else {},
        }
        for key in PASSTHROUGH_FIELDS:
            if key in example:
                record[key] = example[key]
        if example.get("answer_aliases"):
            from src.qa_metrics import score_strict_qa

            record.update(score_strict_qa(prediction, example["answer_aliases"]))
        if extra_fields and idx < len(extra_fields) and extra_fields[idx]:
            record.update(extra_fields[idx])
        per_example.append(record)

    num_examples = len(examples)
    proxy_summary = _proxy_summary(extra_fields)
    return {
        "condition": condition,
        "created_at": datetime.now().isoformat(),
        "run_config": run_config or {},
        "summary": {
            "num_examples": num_examples,
            "accuracy": (correct_count / num_examples) if num_examples else 0.0,
            "failure_rate": (failed_count / num_examples) if num_examples else 0.0,
            "tokens": merge_usages(usages),
            **proxy_summary,
        },
        "examples": per_example,
    }


def _proxy_summary(extra_fields: Optional[list[dict[str, Any]]]) -> dict[str, Any]:
    """Proxy counters are cumulative, so the final successful snapshot is exact."""
    if not extra_fields:
        return {}
    for fields in reversed(extra_fields):
        if "proxy_requests" in fields:
            return {
                "proxy": {
                    key.removeprefix("proxy_"): value
                    for key, value in fields.items()
                    if key.startswith("proxy_")
                }
            }
    return {}


def merge_usages(usages: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, dict[str, Any]] = {}
    total_cost = 0.0
    has_cost = False

    for usage in usages:
        for model, stats in usage.get("model_usage_summaries", {}).items():
            entry = merged.setdefault(
                model,
                {"total_calls": 0, "total_input_tokens": 0, "total_output_tokens": 0},
            )
            entry["total_calls"] += stats.get("total_calls", 0)
            entry["total_input_tokens"] += stats.get("total_input_tokens", 0)
            entry["total_output_tokens"] += stats.get("total_output_tokens", 0)
            if "total_cost" in stats:
                entry["total_cost"] = entry.get("total_cost", 0.0) + stats["total_cost"]

        if "total_cost" in usage:
            total_cost += usage["total_cost"]
            has_cost = True

    result: dict[str, Any] = {"model_usage_summaries": merged}
    if has_cost:
        result["total_cost"] = total_cost
    return result


def write_metrics(condition: str, run: dict[str, Any], timestamp: Optional[str] = None) -> None:
    output_dir = Path(config.RESULTS_METRICS_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = timestamp or datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = output_dir / f"{condition}_{timestamp}.json"
    from src.persistence import atomic_write_json
    atomic_write_json(path, run)


if __name__ == "__main__":
    main()
