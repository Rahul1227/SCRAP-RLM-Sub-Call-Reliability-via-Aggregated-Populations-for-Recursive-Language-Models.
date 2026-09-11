"""Phase B check: does the aggregator actually do anything, before it's wired
into RLM or the proxy.

Three passes, cheapest first, so a rate-limit problem shows up early instead
of burning the full 12-call budget blind:

  connection check     1 call
  small run   (N=2 K=2 T=1)   4 calls
  full run    (N=4 K=2 T=2)  12 calls, gated behind CONFIRM_LARGE_RUN

Run with: python -m experiments.verify_aggregator
Results get written to results/metrics/phase_b_check_<timestamp>.json.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src import config
from src.aggregator import RSAAggregator
from src.nim_client import NIMClient
from src.progress import ProgressCounter

QUESTION = "What is 12 + 7? Reply with just the number, nothing else."
EXPECTED_ANSWER = "19"


def main() -> None:
    results = {
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "timestamp": datetime.now().isoformat(),
        "connection_check": check_connection(),
        "small_run": check_aggregation(population_size=2, aggregation_k=2, num_rounds=1),
    }

    if within_budget(12, "full_run"):
        results["full_run"] = check_aggregation(population_size=4, aggregation_k=2, num_rounds=2)

    save_results(results)
    print("\nDone. Phase B looks reachable end to end.")


def within_budget(estimate: int, label: str) -> bool:
    if estimate <= config.LARGE_RUN_CALL_THRESHOLD or config.CONFIRM_LARGE_RUN:
        return True
    print(
        f"\nSkipping {label} ({estimate} calls): over the "
        f"{config.LARGE_RUN_CALL_THRESHOLD}-call threshold. Set CONFIRM_LARGE_RUN=yes "
        "in .env to run it."
    )
    return False


def check_connection() -> dict:
    print(f"Checking connection to {config.MODEL_PROVIDER} ({config.ACTIVE_MODEL_NAME})...")
    started = time.monotonic()
    client = NIMClient()
    reply = client.chat_completion([{"role": "user", "content": "Reply with exactly the word OK."}])
    elapsed = time.monotonic() - started
    print(f"  reply: {reply!r} ({elapsed:.1f}s)")
    return {"reply": reply, "elapsed_seconds": elapsed}


def check_aggregation(population_size: int, aggregation_k: int, num_rounds: int) -> dict:
    total_calls = population_size * (1 + num_rounds)
    print(
        f"\nRunning aggregation (N={population_size}, K={aggregation_k}, "
        f"T={num_rounds}, {total_calls} calls)..."
    )

    progress = ProgressCounter(total_calls)
    started = time.monotonic()

    aggregator = RSAAggregator(
        population_size=population_size,
        aggregation_k=aggregation_k,
        num_rounds=num_rounds,
    )
    messages = [{"role": "user", "content": QUESTION}]
    answer, trace = aggregator.aggregate_with_trace(messages, on_call_complete=progress.tick)

    elapsed = time.monotonic() - started
    progress.finish()

    print(f"  initial candidates: {trace.initial_candidates}")
    for i, population in enumerate(trace.rounds, start=1):
        print(f"  round {i}: {population}")
    print(f"  final answer: {answer!r} (expected {EXPECTED_ANSWER!r}), {elapsed:.1f}s")

    return {
        "population_size": population_size,
        "aggregation_k": aggregation_k,
        "num_rounds": num_rounds,
        "total_calls": total_calls,
        "initial_candidates": trace.initial_candidates,
        "rounds": trace.rounds,
        "final_answer": answer,
        "expected_answer": EXPECTED_ANSWER,
        "correct": answer.strip() == EXPECTED_ANSWER,
        "candidates_changed": trace.rounds[-1] != trace.initial_candidates,
        "elapsed_seconds": elapsed,
    }


def save_results(results: dict) -> None:
    output_dir = Path(config.RESULTS_METRICS_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = output_dir / f"phase_b_check_{timestamp}.json"
    with open(path, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)
    print(f"Saved results to {path}")


if __name__ == "__main__":
    main()
