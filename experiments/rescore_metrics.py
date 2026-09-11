"""Re-score an existing results/metrics/*.json file with the current scoring
logic, without calling the API again. Useful whenever a scoring bug is fixed
after a run has already spent real quota -- the raw predictions are already
on disk, so there's no need to regenerate them.

Run with: python -m experiments.rescore_metrics <path-to-metrics-json>
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.scoring import score_answer


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python -m experiments.rescore_metrics <path-to-metrics-json>")
        sys.exit(1)

    path = Path(sys.argv[1])
    with open(path, "r", encoding="utf-8") as file:
        run = json.load(file)

    correct_count = 0
    failed_count = 0

    for example in run["examples"]:
        score = score_answer(example["prediction"], example["answer"])
        changed = score["extracted_answer"] != example.get("extracted_answer") or score["correct"] != example.get("correct")
        example.update(score)
        correct_count += int(score["correct"])
        failed_count += int(score["extraction_failed"])
        if changed:
            print(f"  {example['id']}: extracted={score['extracted_answer']!r} correct={score['correct']}")

    num_examples = len(run["examples"])
    run["summary"]["accuracy"] = correct_count / num_examples if num_examples else 0.0
    run["summary"]["failure_rate"] = failed_count / num_examples if num_examples else 0.0

    with open(path, "w", encoding="utf-8") as file:
        json.dump(run, file, indent=2)

    print(f"\nRe-scored {num_examples} examples in {path}")
    print(f"accuracy: {run['summary']['accuracy']:.2f}, failure_rate: {run['summary']['failure_rate']:.2f}")


if __name__ == "__main__":
    main()
