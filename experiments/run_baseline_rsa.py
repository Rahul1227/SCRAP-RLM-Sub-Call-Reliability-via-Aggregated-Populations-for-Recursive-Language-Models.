import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.run_combined import (
    build_prompt_flat,
    build_direct_long_context_prompt,
    build_run_output,
    benchmark_run_metadata,
    confirm_or_exit_aggregator_run,
    load_flat_examples,
    load_long_context_examples,
    write_metrics,
)
from src import config
from src.aggregator import AGGREGATION_METHOD_VERSION, AggregationTrace, RSAAggregator
from src.progress import ProgressCounter
from src.scoring import score_answer

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run RSA-style aggregation without RLM on a selected benchmark."
    )
    parser.add_argument(
        "--benchmark",
        choices=("aime", "long_context"),
        default="aime",
        help="Use long_context for the fair three-way RLM/RSA/combined comparison.",
    )
    args = parser.parse_args()

    if args.benchmark == "long_context":
        examples = load_long_context_examples()
        prompt_builder = build_direct_long_context_prompt
        condition = "baseline_rsa_long_context"
    else:
        examples = load_flat_examples()
        prompt_builder = build_prompt_flat
        condition = "baseline_rsa"

    confirm_or_exit_aggregator_run(condition, len(examples))

    aggregator = RSAAggregator()
    calls_per_example = config.POPULATION_SIZE + (
        config.AGGREGATION_OUTPUTS_PER_ROUND * config.NUM_ROUNDS
    )
    predictions: list[str] = []
    usages: list[dict[str, Any]] = []
    extra_fields: list[dict[str, Any]] = []
    run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_config = build_aggregator_run_config(args.benchmark)

    for i, example in enumerate(examples, start=1):
        print(f"\nExample {i}/{len(examples)}: {example['id']}")
        progress = ProgressCounter(calls_per_example)
        messages = [{"role": "user", "content": prompt_builder(example)}]

        started = time.monotonic()
        try:
            answer, trace = aggregator.aggregate_with_trace(messages, on_call_complete=progress.tick)
            progress.finish()
            predictions.append(answer)
            usages.append(build_usage(trace))
            extra_fields.append(
                build_extra_fields(aggregator, trace, example["answer"], time.monotonic() - started)
            )
        except Exception as exc:
            progress.finish()
            print(f"  FAILED after retries: {type(exc).__name__}: {exc}")
            predictions.append(ERROR_PLACEHOLDER)
            partial = getattr(exc, "aggregation_completions", [])
            usages.append(usage_from_completions(partial))
            extra_fields.append(
                {
                    "elapsed_seconds": time.monotonic() - started,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                    "completions": partial,
                }
            )

        # Save after every example, not just at the end -- a failure on example
        # N shouldn't cost the calls already spent on examples 1..N-1.
        run_so_far = build_run_output(
            condition, examples[:i], predictions, usages, run_config, extra_fields
        )
        write_metrics(condition, run_so_far, timestamp=run_timestamp)

    print(json.dumps(run_so_far, indent=2))


def build_aggregator_run_config(benchmark: str) -> dict[str, Any]:
    return {
        **(benchmark_run_metadata() if benchmark == "long_context" else {}),
        "aggregation_method_version": AGGREGATION_METHOD_VERSION,
        "max_completion_tokens": config.MODEL_MAX_COMPLETION_TOKENS,
        "max_input_characters": config.MODEL_MAX_INPUT_CHARACTERS,
        "allow_cross_provider_fallback": config.ALLOW_CROSS_PROVIDER_FALLBACK,
        "fallback_backends": [
            {"label": backend["label"], "model": backend["model_name"]}
            for backend in config.FALLBACK_CHAIN
        ],
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "reasoning_effort": config.ACTIVE_EXTRA_BODY.get("reasoning_effort")
        if config.ACTIVE_EXTRA_BODY
        else None,
        "population_size": config.POPULATION_SIZE,
        "aggregation_k": config.AGGREGATION_K,
        "num_rounds": config.NUM_ROUNDS,
        "aggregation_outputs_per_round": config.AGGREGATION_OUTPUTS_PER_ROUND,
        "aggregation_temperature": config.AGGREGATION_TEMPERATURE,
        "aggregation_seed": config.AGGREGATION_SEED,
        "consensus_guard_min_votes": config.CONSENSUS_GUARD_MIN_VOTES,
        "benchmark": benchmark,
    }


def build_extra_fields(
    aggregator: RSAAggregator,
    trace: AggregationTrace,
    ground_truth: str,
    elapsed_seconds: float,
) -> dict[str, Any]:
    """Saves the full trace plus two baseline comparison points, so later
    analysis can ask "did aggregation actually help" per example, not just
    look at the final accuracy number:
      - single_shot: score of just the first generated candidate alone
        (mimics a no-aggregation, N=1 baseline)
      - initial_majority: score of a plain majority vote over the initial N
        candidates, with zero LLM-based aggregation rounds
      - the actual final answer (already scored elsewhere) is the full T-round
        aggregation result
    """
    single_shot_answer = trace.initial_candidates[0]
    initial_majority_answer = aggregator._select_final_answer(trace.initial_candidates)

    total_calls = len(trace.initial_candidates) + sum(len(population) for population in trace.rounds)

    return {
        "elapsed_seconds": elapsed_seconds,
        "num_calls": total_calls,
        "initial_candidates": trace.initial_candidates,
        "rounds": trace.rounds,
        "selection_source": trace.selection_source,
        "aggregation_method_version": trace.method_version,
        "completions": trace.completions,
        "single_shot_answer": single_shot_answer,
        "single_shot_correct": score_answer(single_shot_answer, ground_truth)["correct"],
        "initial_majority_answer": initial_majority_answer,
        "initial_majority_correct": score_answer(initial_majority_answer, ground_truth)["correct"],
    }


def build_usage(trace: Any) -> dict[str, Any]:
    return usage_from_completions(trace.completions if trace is not None else [])


def usage_from_completions(completions: list[dict[str, Any]]) -> dict[str, Any]:
    models: dict[str, dict[str, int]] = {}
    for completion in completions:
        for attempt in completion.get("attempt_history", []):
            if "prompt_tokens" not in attempt:
                continue
            model = attempt.get("model_name", "unknown")
            usage = models.setdefault(model, {"total_calls": 0, "total_input_tokens": 0, "total_output_tokens": 0})
            usage["total_calls"] += 1
            usage["total_input_tokens"] += attempt.get("prompt_tokens", 0)
            usage["total_output_tokens"] += attempt.get("completion_tokens", 0)
    return {"model_usage_summaries": models}


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


if __name__ == "__main__":
    main()
