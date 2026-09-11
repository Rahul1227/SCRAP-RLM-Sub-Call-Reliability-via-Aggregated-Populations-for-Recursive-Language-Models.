import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src import config
from src.scoring import score_answer

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    require_rlm_runtime()
    add_rlm_to_path()

    from rlm import RLM
    from rlm.logger import RLMLogger

    examples = load_long_context_examples()
    confirm_or_exit_rlm_run("combined", len(examples))

    logger = RLMLogger(log_dir=config.RESULTS_LOG_DIR, file_name="combined_rlm_proxy")
    predictions: list[str] = []
    usages: list[dict[str, Any]] = []
    extra_fields: list[dict[str, Any]] = []
    run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_config = build_rlm_run_config()

    for i, example in enumerate(examples, start=1):
        print(f"\nExample {i}/{len(examples)}: {example['id']}")
        rlm = RLM(
            backend="openai",
            backend_kwargs=root_backend_kwargs(),
            other_backends=["openai"],
            other_backend_kwargs=[proxy_backend_kwargs()],
            environment="local",
            max_depth=config.RLM_MAX_DEPTH,
            max_iterations=config.RLM_MAX_ITERATIONS,
            max_concurrent_subcalls=config.RLM_MAX_CONCURRENT_SUBCALLS,
            logger=logger,
            verbose=True,
        )

        started = time.monotonic()
        try:
            result = rlm.completion(build_prompt(example))
            predictions.append(result.response)
            usages.append(result.usage_summary.to_dict())
            extra_fields.append({"elapsed_seconds": time.monotonic() - started})
        except Exception as exc:
            print(f"  FAILED: {exc}")
            predictions.append(ERROR_PLACEHOLDER)
            usages.append({"model_usage_summaries": {}})
            extra_fields.append({"elapsed_seconds": time.monotonic() - started})

        # Save after every example, not just at the end -- RLM runs are the
        # most expensive per example, so a crash on example N shouldn't cost
        # the calls already spent on examples 1..N-1.
        run_so_far = build_run_output(
            "combined", examples[:i], predictions, usages, run_config, extra_fields
        )
        write_metrics("combined", run_so_far, timestamp=run_timestamp)

    print(json.dumps(run_so_far, indent=2))


def build_rlm_run_config() -> dict[str, Any]:
    return {
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "reasoning_effort": config.ACTIVE_EXTRA_BODY.get("reasoning_effort")
        if config.ACTIVE_EXTRA_BODY
        else None,
        "rlm_max_iterations": config.RLM_MAX_ITERATIONS,
        "rlm_max_depth": config.RLM_MAX_DEPTH,
        "rlm_max_concurrent_subcalls": config.RLM_MAX_CONCURRENT_SUBCALLS,
    }


def require_rlm_runtime() -> None:
    if sys.version_info < (3, 11):
        raise RuntimeError("RLM requires Python 3.11 or newer in this cloned version.")


def add_rlm_to_path() -> None:
    rlm_path = Path(__file__).resolve().parents[1] / "rlm"
    sys.path.insert(0, str(rlm_path))


def load_long_context_examples() -> list[dict[str, Any]]:
    """S-NIAH examples: the only dataset that actually forces RLM to recurse."""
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
    sub-call per example) and asks for explicit opt-in past the PLAN.md threshold."""
    lower_bound_estimate = num_examples * 2
    print(
        f"[{condition}] Running RLM over {num_examples} example(s). "
        f"At least ~{lower_bound_estimate} {config.MODEL_PROVIDER} calls expected; RLM's own "
        "recursion may add more depending on how many sub-calls it issues per example."
    )
    _enforce_confirmation(condition, lower_bound_estimate)


def confirm_or_exit_aggregator_run(condition: str, num_examples: int) -> None:
    """The aggregator's call count is deterministic: N initial candidates plus
    N calls per aggregation round, times T rounds, per example."""
    calls_per_example = config.POPULATION_SIZE * (1 + config.NUM_ROUNDS)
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
        "confirmation threshold (see PLAN.md section 6). Set CONFIRM_LARGE_RUN=yes in "
        ".env to proceed, or lower MAX_EXAMPLES_PER_RUN / POPULATION_SIZE / NUM_ROUNDS first."
    )
    sys.exit(1)


def root_backend_kwargs() -> dict[str, Any]:
    """Kwargs for RLM's root call, which always goes straight to the active
    provider (Groq by default, or NIM if MODEL_PROVIDER=nim in .env)."""
    return {
        "base_url": config.ACTIVE_BASE_URL,
        "api_key": config.ACTIVE_API_KEY,
        "model_name": config.ACTIVE_MODEL_NAME,
        "sampling_args": {"extra_body": config.ACTIVE_EXTRA_BODY},
    }


def proxy_backend_kwargs() -> dict[str, Any]:
    return {
        "base_url": config.PROXY_BASE_URL,
        "api_key": config.PROXY_API_KEY,
        # Distinct from the root model name so RLM's own usage tracking
        # separates direct root-model calls from proxy-aggregated sub-calls in
        # result.usage_summary -- purely a label for that purpose. The proxy
        # always runs config.ACTIVE_MODEL_NAME internally regardless of what
        # name it's asked for; it just echoes back whatever it's given.
        "model_name": f"{config.ACTIVE_MODEL_NAME}-via-aggregator",
    }


def build_prompt(example: dict[str, str]) -> str:
    """For long-context (S-NIAH) examples: context plus question."""
    return (
        "Use the context to answer the question. Return only the final answer.\n\n"
        f"Context:\n{example['context']}\n\n"
        f"Question:\n{example['question']}"
    )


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
        "needle_depth_fraction",
        "source_title",
        "source",
        "task_type",
    )

    per_example = []
    correct_count = 0
    failed_count = 0

    for idx, (example, prediction) in enumerate(zip(examples, predictions)):
        score = score_answer(prediction, example["answer"])
        correct_count += int(score["correct"])
        failed_count += int(score["extraction_failed"])
        record = {
            "id": example["id"],
            "question": example["question"],
            "answer": example["answer"],
            "prediction": prediction,
            **score,
        }
        for key in PASSTHROUGH_FIELDS:
            if key in example:
                record[key] = example[key]
        if extra_fields and idx < len(extra_fields) and extra_fields[idx]:
            record.update(extra_fields[idx])
        per_example.append(record)

    num_examples = len(examples)
    return {
        "condition": condition,
        "created_at": datetime.now().isoformat(),
        "run_config": run_config or {},
        "summary": {
            "num_examples": num_examples,
            "accuracy": (correct_count / num_examples) if num_examples else 0.0,
            "failure_rate": (failed_count / num_examples) if num_examples else 0.0,
            "tokens": merge_usages(usages),
        },
        "examples": per_example,
    }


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
    with open(path, "w", encoding="utf-8") as file:
        json.dump(run, file, indent=2)


if __name__ == "__main__":
    main()
