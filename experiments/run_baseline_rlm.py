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
    build_root_prompt,
    build_rlm_run_config,
    build_run_output,
    count_recorded_subcalls,
    direct_subcall_backend_kwargs,
    confirm_or_exit_rlm_run,
    load_long_context_examples,
    require_rlm_runtime,
    root_backend_kwargs,
    subcall_sampling_args,
    verification_system_prompt,
    write_metrics,
)
from src import config
from src import inference_accounting

ERROR_PLACEHOLDER = "[ERROR: no answer produced]"


def main() -> None:
    require_rlm_runtime()
    add_rlm_to_path()

    from rlm.logger import RLMLogger
    from src.verification_protocol import VerificationProtocol, VerifiedRLM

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
        protocol = VerificationProtocol(example["question"], example["context"])
        rlm = VerifiedRLM(
            protocol=protocol,
            backend="thesis_fallback",
            backend_kwargs=root_backend_kwargs(),
            other_backends=["thesis_fallback"],
            other_backend_kwargs=[direct_subcall_backend_kwargs()],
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
                }
            )
        except Exception as exc:
            print(f"  FAILED: {type(exc).__name__}: {exc}")
            predictions.append(ERROR_PLACEHOLDER)
            usages.append({"model_usage_summaries": {}})
            extra_fields.append(
                {
                    "elapsed_seconds": time.monotonic() - started,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                    **protocol.audit(),
                }
            )

        extra_fields[-1]["direct_inference"] = inference_accounting.snapshot()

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
