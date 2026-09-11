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
    build_run_output,
    confirm_or_exit_aggregator_run,
    load_flat_examples,
    write_metrics,
)
from src import config
from src.aggregator import AggregationTrace, RSAAggregator
from src.progress import ProgressCounter
from src.scoring import score_answer

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    examples = load_flat_examples()
    confirm_or_exit_aggregator_run("baseline_rsa", len(examples))

    aggregator = RSAAggregator()
    calls_per_example = config.POPULATION_SIZE * (1 + config.NUM_ROUNDS)
    predictions: list[str] = []
    usages: list[dict[str, Any]] = []
    extra_fields: list[dict[str, Any]] = []
    run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    run_config = build_aggregator_run_config()

    for i, example in enumerate(examples, start=1):
        print(f"\nExample {i}/{len(examples)}: {example['id']}")
        progress = ProgressCounter(calls_per_example)
        messages = [{"role": "user", "content": build_prompt_flat(example)}]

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
            print(f"  FAILED after retries: {exc}")
            predictions.append(ERROR_PLACEHOLDER)
            usages.append(build_usage(None))
            extra_fields.append({"elapsed_seconds": time.monotonic() - started})

        # Save after every example, not just at the end -- a failure on example
        # N shouldn't cost the calls already spent on examples 1..N-1.
        run_so_far = build_run_output(
            "baseline_rsa", examples[:i], predictions, usages, run_config, extra_fields
        )
        write_metrics("baseline_rsa", run_so_far, timestamp=run_timestamp)

    print(json.dumps(run_so_far, indent=2))


def build_aggregator_run_config() -> dict[str, Any]:
    return {
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "reasoning_effort": config.ACTIVE_EXTRA_BODY.get("reasoning_effort")
        if config.ACTIVE_EXTRA_BODY
        else None,
        "population_size": config.POPULATION_SIZE,
        "aggregation_k": config.AGGREGATION_K,
        "num_rounds": config.NUM_ROUNDS,
        "aggregation_temperature": config.AGGREGATION_TEMPERATURE,
        "aggregation_seed": config.AGGREGATION_SEED,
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
        "single_shot_answer": single_shot_answer,
        "single_shot_correct": score_answer(single_shot_answer, ground_truth)["correct"],
        "initial_majority_answer": initial_majority_answer,
        "initial_majority_correct": score_answer(initial_majority_answer, ground_truth)["correct"],
    }


def build_usage(trace: Any) -> dict[str, Any]:
    if trace is None:
        return {
            "model_usage_summaries": {
                "aggregator_proxy_accounting_pending": {
                    "total_calls": 0,
                    "total_input_tokens": 0,
                    "total_output_tokens": 0,
                }
            }
        }

    total_calls = len(trace.initial_candidates) + sum(len(population) for population in trace.rounds)
    all_texts = trace.initial_candidates + [text for population in trace.rounds for text in population]
    input_tokens = sum(estimate_tokens(text) for text in all_texts)
    return {
        "model_usage_summaries": {
            "aggregator_proxy_accounting_pending": {
                "total_calls": total_calls,
                # Word-count proxy, not a real tokenizer -- do not cite these as
                # exact token counts in the writeup.
                "total_input_tokens": input_tokens,
                "total_output_tokens": input_tokens,
            }
        }
    }


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


if __name__ == "__main__":
    main()
