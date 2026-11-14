import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.run_baseline_rsa import build_extra_fields, build_usage
from experiments.run_combined import (
    build_prompt_flat,
    build_run_output,
    load_flat_examples,
    write_metrics,
)
from src import config
from src.aggregator import RSAAggregator
from src.progress import ProgressCounter

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    examples = load_flat_examples()
    confirm_or_exit_ablation_run(len(examples))

    all_runs = []
    for population_size in config.ABLATION_POPULATION_SIZES:
        condition = f"ablation_population_{population_size}"
        calls_per_example = population_size + (
            config.AGGREGATION_OUTPUTS_PER_ROUND * config.NUM_ROUNDS
        )
        aggregator = RSAAggregator(population_size=population_size)
        run_config = build_ablation_run_config(population_size)
        predictions: list[str] = []
        usages: list[dict[str, Any]] = []
        extra_fields: list[dict[str, Any]] = []
        run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

        for i, example in enumerate(examples, start=1):
            print(f"\n[{condition}] Example {i}/{len(examples)}: {example['id']}")
            progress = ProgressCounter(calls_per_example)
            messages = [{"role": "user", "content": build_prompt_flat(example)}]

            started = time.monotonic()
            try:
                answer, trace = aggregator.aggregate_with_trace(
                    messages, on_call_complete=progress.tick
                )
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

            # Save after every example, not just at the end -- a failure on
            # example N shouldn't cost the calls already spent on 1..N-1.
            run_so_far = build_run_output(
                condition, examples[:i], predictions, usages, run_config, extra_fields
            )
            write_metrics(condition, run_so_far, timestamp=run_timestamp)

        all_runs.append(run_so_far)

    print(json.dumps(all_runs, indent=2))


def build_ablation_run_config(population_size: int) -> dict[str, Any]:
    return {
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "reasoning_effort": config.ACTIVE_EXTRA_BODY.get("reasoning_effort")
        if config.ACTIVE_EXTRA_BODY
        else None,
        "population_size": population_size,
        "aggregation_k": config.AGGREGATION_K,
        "num_rounds": config.NUM_ROUNDS,
        "aggregation_outputs_per_round": config.AGGREGATION_OUTPUTS_PER_ROUND,
        "aggregation_temperature": config.AGGREGATION_TEMPERATURE,
        "aggregation_seed": config.AGGREGATION_SEED,
    }


def confirm_or_exit_ablation_run(num_examples: int) -> None:
    """Deterministic call count: for each population size in the sweep, N*(1+T)
    calls per example, summed across the whole sweep."""
    total_estimate = 0
    for population_size in config.ABLATION_POPULATION_SIZES:
        total_estimate += (
            population_size + (config.AGGREGATION_OUTPUTS_PER_ROUND * config.NUM_ROUNDS)
        ) * num_examples

    print(
        f"[ablation] Running the aggregator over {num_examples} example(s) across "
        f"population sizes {config.ABLATION_POPULATION_SIZES} at T={config.NUM_ROUNDS}: "
        f"exactly {total_estimate} {config.MODEL_PROVIDER} calls total."
    )
    if total_estimate <= config.LARGE_RUN_CALL_THRESHOLD or config.CONFIRM_LARGE_RUN:
        return
    print(
        f"[ablation] This exceeds the project's {config.LARGE_RUN_CALL_THRESHOLD}-call "
        "confirmation threshold (see README.md configuration reference). Set CONFIRM_LARGE_RUN=yes in "
        ".env to proceed, or lower MAX_EXAMPLES_PER_RUN / ABLATION_POPULATION_SIZES / NUM_ROUNDS first."
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
