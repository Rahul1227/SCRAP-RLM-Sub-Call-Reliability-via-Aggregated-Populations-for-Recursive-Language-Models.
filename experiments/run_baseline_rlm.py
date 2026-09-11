import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from experiments.run_combined import (
    add_rlm_to_path,
    build_prompt,
    build_rlm_run_config,
    build_run_output,
    confirm_or_exit_rlm_run,
    load_long_context_examples,
    require_rlm_runtime,
    root_backend_kwargs,
    write_metrics,
)
from src import config

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    require_rlm_runtime()
    add_rlm_to_path()

    from rlm import RLM
    from rlm.logger import RLMLogger

    examples = load_long_context_examples()
    confirm_or_exit_rlm_run("baseline_rlm", len(examples))

    logger = RLMLogger(log_dir=config.RESULTS_LOG_DIR, file_name="baseline_rlm")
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
            "baseline_rlm", examples[:i], predictions, usages, run_config, extra_fields
        )
        write_metrics("baseline_rlm", run_so_far, timestamp=run_timestamp)

    print(json.dumps(run_so_far, indent=2))


if __name__ == "__main__":
    main()
