"""Compare three matched README runs without modifying their predictions."""

import argparse
import json
from pathlib import Path

from experiments.compare_aggregation import paired_comparison, strict_metrics
from src.qa_metrics import score_strict_qa


def compare_runs(runs: list[dict]) -> dict:
    expected_conditions = ["baseline_rlm", "baseline_rsa_long_context", "combined"]
    if [run["condition"] for run in runs] != expected_conditions:
        raise ValueError("Supply baseline RLM, RSA long_context, then combined, in that order.")
    reference = [(row["id"], row["question"], row["answer"]) for row in runs[0]["examples"]]
    if not reference or len({row[0] for row in reference}) != len(reference):
        raise ValueError("Runs must contain unique, nonempty example selections.")
    for run in runs[1:]:
        if [(row["id"], row["question"], row["answer"]) for row in run["examples"]] != reference:
            raise ValueError("The runs do not have the same ordered examples/questions/answers.")
        if [row.get("answer_aliases") for row in run["examples"]] != [row.get("answer_aliases") for row in runs[0]["examples"]]:
            raise ValueError("The runs do not have the same reference answer aliases.")
    shared = ("provider", "model", "reasoning_effort", "max_completion_tokens",
              "population_size", "aggregation_k", "num_rounds",
              "aggregation_outputs_per_round", "aggregation_temperature", "aggregation_seed",
              "benchmark_sha256", "scoring_version", "max_input_characters", "max_request_token_bound", "allow_cross_provider_fallback")
    for key in shared:
        if len({json.dumps(run.get("run_config", {}).get(key), sort_keys=True) for run in runs}) != 1:
            raise ValueError(f"Run configuration differs: {key}")
    config_coverage = []
    values = [run.get("run_config", {}).get("consensus_guard_min_votes") for run in runs]
    recorded = [value for value in values if value is not None]
    if len(set(recorded)) > 1:
        raise ValueError("Run configuration differs: consensus_guard_min_votes")
    if len(recorded) != len(runs):
        config_coverage.append("Historical consensus_guard_min_votes is incomplete; missing values are unknown.")
    for key in ("verification_protocol", "root_temperature", "evidence_policy", "compact_root_action", "rlm_max_iterations", "rlm_max_depth", "rlm_max_concurrent_subcalls"):
        if runs[0].get("run_config", {}).get(key) != runs[2].get("run_config", {}).get(key):
            raise ValueError(f"RLM protocol differs: {key}")

    outcomes = {}
    summaries = {}
    details = []
    count = len(reference)
    protocol_issues = []
    for run in runs:
        condition = run["condition"]
        outcomes[condition] = []
        f1_scores = []
        for row in run["examples"]:
            if row.get("answer_aliases"):
                score = score_strict_qa(row["prediction"], row["answer_aliases"])
                exact, f1 = score["strict_correct"], score["token_f1"]
            else:
                exact, f1 = strict_metrics(row["prediction"], row["answer"])
            if row.get("execution_failed") or row.get("error_type") or row.get("extraction_failed"):
                exact, f1 = False, 0.0
            outcomes[condition].append(exact)
            f1_scores.append(f1)
            if condition != "baseline_rsa_long_context" and row.get("rlm_subcalls", 0) != 1:
                protocol_issues.append({"condition": condition, "id": row["id"],
                                        "recorded_subcalls": row.get("rlm_subcalls", 0)})
        failures = sum(bool(row.get("execution_failed") or row.get("error_type")
                            or row.get("extraction_failed")) for row in run["examples"])
        summaries[condition] = {
            "correct_strict": sum(outcomes[condition]), "num_examples": count,
            "strict_exact_match": sum(outcomes[condition]) / count,
            "token_f1": sum(f1_scores) / count,
            "legacy_accuracy": run["summary"]["accuracy"],
            "failures": failures,
            "mean_elapsed_seconds": sum(row.get("elapsed_seconds", 0) for row in run["examples"]) / count,
            "proxy": run["summary"].get("proxy"),
            "full_context_verification_fallbacks": sum(bool(row.get("full_context_fallback")) for row in run["examples"]),
            "root_selected_full_context": sum(bool(row.get("selected_full_context")) and not row.get("full_context_fallback") for row in run["examples"]),
            "usage": run["summary"].get("tokens", {}),
        }
    for index, (example_id, question, gold) in enumerate(reference):
        details.append({"id": example_id, "question": question, "answer": gold,
                        "predictions": {run["condition"]: run["examples"][index]["prediction"] for run in runs},
                        "strict_correct": {name: values[index] for name, values in outcomes.items()}})
    combined = outcomes["combined"]
    comparisons = {name: paired_comparison(combined, outcomes[name]) for name in expected_conditions[:2]}
    better = all(result["accuracy_delta"] > 0 for result in comparisons.values())
    significant = better and all(result["paired_exact_p_value_two_sided"] < 0.05 for result in comparisons.values())
    return {
        "num_examples": count,
        "shared_config": {key: runs[0]["run_config"].get(key) for key in shared},
        "summary": summaries, "combined_vs_baselines": comparisons,
        "combined_higher_strict_accuracy_than_both": better,
        "combined_matches_or_exceeds_both": all(result["accuracy_delta"] >= 0 for result in comparisons.values()),
        "paired_p_below_0_05_against_both_unadjusted": significant,
        "protocol_issues": protocol_issues,
        "configuration_coverage_notes": config_coverage,
        "interpretation": "One run per method on the fixed benchmark; does not establish general superiority. Protocol issues include failures or noncompliant delegation. Legacy accuracy includes substring matches; strict EM and token F1 are reported separately. Retry and aggregation token costs are not fully measured.",
        "examples": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_rlm", type=Path)
    parser.add_argument("baseline_rsa", type=Path)
    parser.add_argument("combined", type=Path)
    parser.add_argument("--output", type=Path, default=Path("results/metrics/three_way_comparison.json"))
    args = parser.parse_args()
    paths = [args.baseline_rlm, args.baseline_rsa, args.combined]
    if args.output.resolve() in [path.resolve() for path in paths]:
        parser.error("Output must differ from the source metrics.")
    report = compare_runs([json.loads(path.read_text(encoding="utf-8")) for path in paths])
    report["source_files"] = [str(path) for path in paths]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "examples"}, indent=2))


if __name__ == "__main__":
    main()
