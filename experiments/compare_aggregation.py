"""Compare final aggregation with its paired single-shot and voting controls.

Reads saved RSA traces without making API calls or modifying source results.
"""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from src.scoring import extract_boxed_answer, extract_labeled_answer, normalize_answer


def strict_metrics(prediction: str, expected: str) -> tuple[bool, float]:
    if not prediction.strip() or prediction.startswith("[ERROR:"):
        return False, 0.0
    answer = extract_boxed_answer(prediction) or extract_labeled_answer(prediction) or prediction
    actual = normalize_answer(answer)
    gold = normalize_answer(expected)
    overlap = sum((Counter(actual.split()) & Counter(gold.split())).values())
    total = len(actual.split()) + len(gold.split())
    return actual == gold, 2 * overlap / total if total else 0.0


def paired_comparison(final: list[bool], control: list[bool]) -> dict:
    wins = sum(a and not b for a, b in zip(final, control))
    losses = sum(b and not a for a, b in zip(final, control))
    discordant = wins + losses
    p_value = min(1.0, 2 * sum(math.comb(discordant, i) for i in range(min(wins, losses) + 1)) / 2**discordant)
    return {"wins": wins, "losses": losses, "ties": len(final) - discordant,
            "accuracy_delta": (wins - losses) / len(final) if final else 0.0,
            "paired_exact_p_value_two_sided": p_value}


def compare(run: dict) -> dict:
    rows = run["examples"]
    if not rows:
        raise ValueError("The run has no examples.")
    methods = {"single_shot": [], "initial_majority": [], "final": []}
    f1 = {name: [] for name in methods}
    missing_controls = 0
    for row in rows:
        if "initial_candidates" not in row:
            if not row.get("error_type") and not row["prediction"].startswith("[ERROR:"):
                raise ValueError(f"Example {row['id']} has no paired candidate trace.")
            missing_controls += 1
        predictions = {
            "single_shot": row.get("single_shot_answer", ""),
            "initial_majority": row.get("initial_majority_answer", ""),
            "final": row["prediction"],
        }
        for name, prediction in predictions.items():
            exact, token_f1 = strict_metrics(prediction, row["answer"])
            methods[name].append(exact)
            f1[name].append(token_f1)
    return {
        "condition": run["condition"], "run_config": run.get("run_config", {}),
        "num_examples": len(rows), "examples_without_completed_trace": missing_controls,
        "metrics": {name: {"strict_exact_match": sum(values) / len(rows),
                            "token_f1": sum(f1[name]) / len(rows)} for name, values in methods.items()},
        "final_vs_single_shot": paired_comparison(methods["final"], methods["single_shot"]),
        "final_vs_initial_majority": paired_comparison(methods["final"], methods["initial_majority"]),
        "interpretation": "Paired controls share the initial candidate population. Missing failed traces count as failures for every method; these cannot measure a standalone one-shot service. Strict EM and token F1 are separate; substring containment is not correctness. This does not establish superiority over RLM or on other tasks.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = compare(json.loads(args.metrics.read_text(encoding="utf-8")))
    serialized = json.dumps(report, indent=2)
    if args.output:
        if args.output.resolve() == args.metrics.resolve():
            parser.error("Output must differ from source metrics.")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()
