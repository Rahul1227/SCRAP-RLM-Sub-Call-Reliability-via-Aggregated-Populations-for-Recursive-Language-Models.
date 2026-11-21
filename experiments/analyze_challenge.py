"""Analyse a prospectively typed, matched synthetic challenge without inference.

Historical QA analyses are intentionally unchanged. The primary metric here is
task-specific exact success, fixed in the run manifest before execution. All
selected items remain in denominators. No monetary prices or invented F1 scores
are exported.
"""

import argparse
import csv
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from experiments.analyze_detailed import resource_rows
from experiments.analyze_multibench import (
    COLORS, CONDITIONS, FAMILY_LABELS, LABELS, PUBLIC_PROFILE_KEYS,
    holm_adjust, select_runs, wilson_interval,
)
from experiments.compare_aggregation import paired_comparison
from src import task_scoring
from src.efficiency import _number

SCORING_VERSION = task_scoring.SCORING_VERSION
NOTE = (
    "Exploratory targeted synthetic challenge, not an official benchmark or a confirmatory study. "
    "One response per method/item; every item and failure remains in the denominator. "
    "Typed exact scoring was declared before inference and is applied identically to all methods. "
    "Wall time includes client pacing, provider waits and retries. Usage is recorded provider usage; "
    "missing measurements remain unknown. Proxy tokens are counted once. "
    "No price estimate or synthetic token F1 is reported."
)
SHARED_KEYS = (
    "provider", "model", "reasoning_effort", "max_completion_tokens",
    "max_input_characters", "max_request_token_bound", "allow_cross_provider_fallback",
    "population_size", "aggregation_k", "num_rounds", "aggregation_outputs_per_round",
    "aggregation_temperature", "aggregation_seed", "consensus_guard_min_votes",
    "benchmark_sha256", "scoring_version", "task_scoring_version",
)
RESOURCE_FIELDS = (
    "prompt_tokens", "completion_tokens", "total_tokens", "direct_logical_calls",
    "aggregation_logical_calls", "logical_upstream_calls", "upstream_attempts", "retry_attempts",
)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def _total(values):
    values = list(values)
    return sum(values) if values and all(v is not None for v in values) else None


def _family_label(value):
    return FAMILY_LABELS.get(value, value.replace("_", " ").capitalize())


def _validate_manifest(manifest, dataset_sha256):
    if manifest.get("status") != "complete":
        raise ValueError("Challenge analysis requires a completed run manifest.")
    if manifest.get("dataset_sha256") != dataset_sha256:
        raise ValueError("Dataset hash differs from the run manifest.")
    order = manifest.get("method_order")
    if not isinstance(order, list) or len(order) != 3 or set(order) != set(CONDITIONS):
        raise ValueError("Manifest method_order must contain each condition exactly once.")
    policy = manifest.get("scoring_policy", {})
    if (policy.get("primary") != SCORING_VERSION
            or policy.get("frozen_before_inference") is not True
            or policy.get("answer_type_field") != "answer_type"):
        raise ValueError("Manifest must declare the frozen prospective typed scoring policy.")
    source = manifest.get("source_sha256", {})
    scorer_hash = next((value for key, value in source.items()
                        if key.replace("\\", "/") == "src/task_scoring.py"), None)
    if scorer_hash != digest(Path(task_scoring.__file__).read_bytes()):
        raise ValueError("Frozen task scorer source is missing or differs from this analyzer.")


def _validate_shared_config(runs, dataset_sha256):
    required = ("provider", "model", "benchmark_sha256", "scoring_version",
                "max_completion_tokens", "max_input_characters")
    for key in required:
        if any(run.get("run_config", {}).get(key) is None for run in runs):
            raise ValueError(f"Missing run fingerprint: {key}")
    for key in SHARED_KEYS:
        values = {json.dumps(run["run_config"].get(key), sort_keys=True) for run in runs}
        if len(values) != 1:
            raise ValueError(f"Run configuration differs: {key}")
    if any(run["run_config"]["benchmark_sha256"] != dataset_sha256 for run in runs):
        raise ValueError("Run dataset fingerprint differs from the snapshot.")
    aggregation_version = runs[2]["run_config"].get("aggregation_method_version")
    if (aggregation_version is not None
            and runs[1]["run_config"].get("aggregation_method_version") != aggregation_version):
        raise ValueError("RSA and Combined aggregation method versions differ.")
    for key in ("verification_protocol", "root_temperature", "evidence_policy", "compact_root_action",
                "rlm_max_iterations", "rlm_max_depth", "rlm_max_concurrent_subcalls"):
        if runs[0]["run_config"].get(key) != runs[2]["run_config"].get(key):
            raise ValueError(f"RLM protocol differs: {key}")
    return {key: runs[0]["run_config"].get(key) for key in SHARED_KEYS}


def _validate_declared_profile(manifest, shared, runs):
    mapping = {"MODEL_PROVIDER": "provider", "GROQ_MODEL_NAME": "model",
               "GROQ_REASONING_EFFORT": "reasoning_effort", "MODEL_MAX_COMPLETION_TOKENS": "max_completion_tokens",
               "MODEL_MAX_INPUT_CHARACTERS": "max_input_characters", "MODEL_MAX_REQUEST_TOKEN_BOUND": "max_request_token_bound",
               "ALLOW_CROSS_PROVIDER_FALLBACK": "allow_cross_provider_fallback", "POPULATION_SIZE": "population_size",
               "AGGREGATION_K": "aggregation_k", "NUM_ROUNDS": "num_rounds",
               "AGGREGATION_OUTPUTS_PER_ROUND": "aggregation_outputs_per_round",
               "AGGREGATION_TEMPERATURE": "aggregation_temperature", "AGGREGATION_SEED": "aggregation_seed",
               "CONSENSUS_GUARD_MIN_VOTES": "consensus_guard_min_votes"}
    for environment_key, config_key in mapping.items():
        expected = manifest.get("profile", {}).get(environment_key)
        if expected is None:
            continue
        actual = shared.get(config_key)
        if isinstance(actual, bool):
            equal = str(expected).casefold() == str(actual).casefold()
        elif isinstance(actual, (int, float)):
            try:
                equal = float(expected) == actual
            except (ValueError, TypeError):
                equal = False
        else:
            equal = expected == actual
        if not equal:
            raise ValueError(f"Run differs from declared profile: {config_key}")
    for environment_key in ("RLM_MAX_ITERATIONS", "RLM_MAX_DEPTH", "RLM_MAX_CONCURRENT_SUBCALLS"):
        expected = manifest.get("profile", {}).get(environment_key)
        if expected is None:
            continue
        for run in (runs[0], runs[2]):
            actual = run["run_config"].get(environment_key.lower())
            if (isinstance(actual, bool) or not isinstance(actual, int)
                    or str(actual) != str(expected)):
                raise ValueError(f"Run differs from declared profile: {environment_key.lower()}")


def _summarize(rows):
    correct = sum(row["task_correct"] for row in rows)
    count = len(rows)
    low, high = wilson_interval(correct, count)
    summary = {
        "num_examples": count, "correct": correct, "task_success_rate": correct / count,
        "descriptive_wilson_95_low": low, "descriptive_wilson_95_high": high,
        "execution_failures": sum(row["execution_failed"] for row in rows),
        "total_seconds": sum(row["elapsed_seconds"] for row in rows),
        "mean_seconds": mean(row["elapsed_seconds"] for row in rows),
    }
    for key in RESOURCE_FIELDS:
        summary[key] = _total(row[key] for row in rows)
    return summary


def build_analysis(dataset, runs, manifest, dataset_sha256):
    """Validate frozen inputs, score all rows, and retain measured resources."""
    _validate_manifest(manifest, dataset_sha256)
    if [run.get("condition") for run in runs] != list(CONDITIONS):
        raise ValueError("Supply RLM, RSA long_context, and Combined in that order.")
    shared = _validate_shared_config(runs, dataset_sha256)
    _validate_declared_profile(manifest, shared, runs)
    if not isinstance(dataset, list) or not dataset:
        raise ValueError("Dataset must be a nonempty list.")
    ids = [source.get("id") for source in dataset]
    if any(not isinstance(item, str) or not item for item in ids) or len(set(ids)) != len(ids):
        raise ValueError("Dataset IDs must be unique nonempty strings.")
    families = list(dict.fromkeys(source.get("dataset_family") for source in dataset))
    if len(families) != 5 or any(not isinstance(family, str) or not family for family in families):
        raise ValueError("This frozen challenge requires exactly five named task families.")
    # Reference validation is performed for the full suite before looking at predictions.
    for source in dataset:
        for field in ("context", "question", "answer"):
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise ValueError(f"Invalid source {field}: {source['id']}")
        aliases = source.get("answer_aliases")
        if not isinstance(aliases, list) or source["answer"] not in aliases:
            raise ValueError(f"Invalid source answer aliases: {source['id']}")
        task_scoring.score_task("", aliases, source.get("answer_type"))
        if source.get("context_sha256") != digest(source["context"].encode("utf-8")):
            raise ValueError(f"Source context hash differs: {source['id']}")
        if manifest.get("split") and source.get("split") != manifest["split"]:
            raise ValueError(f"Dataset split differs: {source['id']}")
    scored = []
    for condition, run in zip(CONDITIONS, runs):
        raw_rows = run.get("examples", [])
        if [row.get("id") for row in raw_rows] != ids:
            raise ValueError("Every method must cover the complete ordered dataset.")
        for source, raw in zip(dataset, raw_rows):
            for key in ("question", "answer", "answer_aliases", "answer_type", "context_sha256"):
                if raw.get(key) != source.get(key):
                    raise ValueError(f"Frozen reference/input differs: {condition} {source['id']} {key}")
            elapsed = raw.get("elapsed_seconds")
            if (isinstance(elapsed, bool) or not isinstance(elapsed, (int, float))
                    or not math.isfinite(elapsed) or elapsed < 0):
                raise ValueError(f"Invalid elapsed_seconds: {condition} {source['id']}")
            prediction = raw.get("prediction")
            score = task_scoring.score_task(prediction, source["answer_aliases"], source["answer_type"])
            # extraction_failed belongs to the historical parser, not this typed parser.
            # A valid typed answer such as 'Answer: A' must not be rejected by article removal.
            reason = next((key for key in ("execution_failed", "error_type", "verification_error",
                                           "verification_failure", "fallback_error") if raw.get(key)), None)
            if condition != "baseline_rsa_long_context" and raw.get("rlm_subcalls") != 1:
                reason = reason or "missing_successful_verification"
            failed = bool(reason)
            scored.append({
                "condition": condition, "id": source["id"], "dataset_family": source["dataset_family"],
                "answer_type": source["answer_type"], "scoring_version": SCORING_VERSION,
                "task_correct": bool(score["strict_correct"]) and not failed,
                "typed_extracted_answer": score["strict_extracted_answer"],
                "prediction": prediction, "answer": source["answer"],
                "answer_aliases": source["answer_aliases"], "execution_failed": failed,
                "failure_reason": reason, "elapsed_seconds": elapsed,
                "context_sha256": source["context_sha256"],
                "context_words": source.get("context_words", len(source["context"].split())),
                "full_context_fallback": raw.get("full_context_fallback"),
                "selected_full_context": raw.get("selected_full_context"),
            })
    # The shared resource helper requires rates. Zero is passed only internally;
    # every cost field is removed immediately and no monetary value is exported.
    rows = resource_rows(runs, scored, 0, 0)
    for row in rows:
        # The common helper retains raw direct-client fields for provenance.
        # Treat malformed measurements as unknown before forming method totals.
        for key in (*RESOURCE_FIELDS, "recorded_prompt_tokens", "recorded_completion_tokens"):
            if _number(row.get(key)) is None:
                row[key] = None
        logical, attempts = row["logical_upstream_calls"], row["upstream_attempts"]
        if logical is not None and attempts is not None and attempts < logical:
            raise ValueError(f"Physical attempts below logical calls: {row['condition']} {row['id']}")
        for key in tuple(row):
            if "cost" in key or "usd" in key:
                row.pop(key)
    methods = {condition: _summarize([row for row in rows if row["condition"] == condition])
               for condition in CONDITIONS}
    by_family = {family: {condition: _summarize([row for row in rows
                    if row["condition"] == condition and row["dataset_family"] == family])
                for condition in CONDITIONS} for family in families}
    paired = {}
    for family in ("overall", *families):
        for baseline in CONDITIONS[:2]:
            outcomes = {condition: [row["task_correct"] for row in rows
                         if row["condition"] == condition
                         and (family == "overall" or row["dataset_family"] == family)]
                        for condition in ("combined", baseline)}
            key = f"{family}:combined_vs_{baseline}"
            paired[key] = {"dataset_family": family, "baseline": baseline,
                           "num_examples": len(outcomes["combined"]),
                           **paired_comparison(outcomes["combined"], outcomes[baseline])}
    for key, value in holm_adjust({key: value["paired_exact_p_value_two_sided"]
                                  for key, value in paired.items()}).items():
        paired[key]["holm_adjusted_p_value"] = value
    return {
        "analysis_version": "prospective-challenge-analysis-v1", "primary_scoring_version": SCORING_VERSION,
        "num_examples": len(dataset), "families": families, "methods": methods, "by_family": by_family,
        "shared_config": shared, "paired_comparisons": paired, "holm_hypothesis_count": len(paired),
        "interpretation": NOTE,
    }, rows


def create_figures(report, rows, output_dir):
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import PercentFormatter
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titleweight": "bold", "figure.facecolor": "white"})
    methods = [report["methods"][condition] for condition in CONDITIONS]
    files = []

    def save(fig, name, note):
        fig.text(.02, .015, note, fontsize=8, va="bottom", color="#475569")
        fig.tight_layout(rect=(0, .14, 1, 1))
        fig.savefig(output_dir / name, dpi=220, bbox_inches="tight")
        plt.close(fig)
        files.append(name)

    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar([LABELS[c] for c in CONDITIONS], [m["task_success_rate"] for m in methods], color=COLORS)
    ax.bar_label(bars, labels=[f"{m['correct']}/{m['num_examples']}" for m in methods], padding=5)
    ax.set_ylim(0, 1.15)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_ylabel("Typed exact success")
    ax.set_title("Prospectively typed challenge: primary success")
    save(fig, "primary_overall.png", "One response per method/item. All failures retained. Exploratory targeted synthetic suite.")

    values = [[report["by_family"][family][condition]["task_success_rate"] for condition in CONDITIONS]
              for family in report["families"]]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.imshow(np.array(values), vmin=0, vmax=1, aspect="auto", cmap="YlGnBu")
    ax.set_xticks(range(3), [LABELS[c] for c in CONDITIONS])
    ax.set_yticks(range(5), [_family_label(f) for f in report["families"]])
    for y, family in enumerate(report["families"]):
        for x, condition in enumerate(CONDITIONS):
            value = report["by_family"][family][condition]
            ax.text(x, y, f"{value['correct']}/{value['num_examples']}", ha="center", va="center",
                    color="white" if value["task_success_rate"] > .65 else "#111827")
    ax.set_title("Primary success by task family")
    save(fig, "family_matrix.png", "Typed exact matches and complete denominators. Small family cells are descriptive.")

    fig, ax = plt.subplots(figsize=(9, 4.8))
    left = np.zeros(2)
    comparisons = [report["paired_comparisons"][f"overall:combined_vs_{c}"] for c in CONDITIONS[:2]]
    for field, colour in (("wins", "#187D64"), ("losses", "#C95B4E"), ("ties", "#A3ADB8")):
        widths = [value[field] for value in comparisons]
        bars = ax.barh(range(2), widths, left=left, color=colour, label=field.capitalize())
        ax.bar_label(bars, labels=[str(v) if v else "" for v in widths], label_type="center")
        left += np.array(widths)
    ax.set_yticks(range(2), [f"Combined vs {LABELS[c]}" for c in CONDITIONS[:2]])
    ax.set_xlabel("Paired questions")
    ax.set_title("Combined primary outcomes against each baseline")
    fig.legend(*ax.get_legend_handles_labels(), loc="lower center", bbox_to_anchor=(.5, .04),
               ncol=3, frameon=False)
    save(fig, "paired_outcomes.png", "Wins/losses refer to Combined. Exact paired tests and Holm adjustment are in analysis.md.")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))
    for ax, field, label in ((axes[0], "total_tokens", "Recorded tokens, complete method total"),
                             (axes[1], "mean_seconds", "Mean item wall time (seconds)")):
        for index, (condition, method) in enumerate(zip(CONDITIONS, methods)):
            value = method[field]
            if value is not None:
                ax.scatter(value, method["task_success_rate"], color=COLORS[index], s=100)
                ax.annotate(LABELS[condition], (value, method["task_success_rate"]),
                            xytext=(5, 8 + 11 * index), textcoords="offset points", fontsize=9)
        ax.set_xlabel(label)
        ax.set_ylim(-.02, 1.15)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylabel("Typed exact success")
        ax.margins(x=.20)
    fig.suptitle("Observed quality and resources")
    save(fig, "resource_tradeoff.png", "Missing token totals are not plotted. Time includes pacing/retries; no equal-budget causal claim.")
    return files


def _write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value) if isinstance(value, (list, dict, tuple)) else value
                             for key, value in row.items()})


def write_artifacts(report, rows, output_dir, figures):
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _write_csv(output_dir / "per_item.csv", rows)
    _write_csv(output_dir / "method_summary.csv", [{"condition": c, **report["methods"][c]} for c in CONDITIONS])
    lines = ["# Prospective typed challenge analysis", "", NOTE, "",
             f"Run: `{report.get('run_id')}`. Primary scorer: `{SCORING_VERSION}`. "
             f"{report['num_examples']} questions per method.", "",
             "| Method | Typed exact matches | Mean seconds | Recorded tokens | Logical calls | Physical attempts | Failures |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    def fmt(value):
        return "unknown" if value is None else f"{value:,.2f}" if isinstance(value, float) else f"{value:,}"
    for condition in CONDITIONS:
        row = report["methods"][condition]
        lines.append(f"| {LABELS[condition]} | {row['correct']}/{row['num_examples']} ({row['task_success_rate']:.1%}) | "
                     + " | ".join(fmt(row[key]) for key in ("mean_seconds", "total_tokens", "logical_upstream_calls",
                                                            "upstream_attempts", "execution_failures")) + " |")
    lines += ["", "## Family results", "", "| Family | RLM | RSA | Combined |", "|---|---:|---:|---:|"]
    for family in report["families"]:
        lines.append(f"| {_family_label(family)} | " + " | ".join(
            f"{report['by_family'][family][c]['correct']}/{report['by_family'][family][c]['num_examples']}"
            for c in CONDITIONS) + " |")
    lines += ["", "## Paired primary comparisons", "",
              "Wins and losses refer to Combined. Family comparisons are descriptive. Holm adjustment covers all 12 predefined overall/family tests.",
              "", "| Family | Baseline | Wins | Losses | Ties | Delta (points) | Exact p | Holm p |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in report["paired_comparisons"].values():
        lines.append(f"| {row['dataset_family']} | {LABELS[row['baseline']]} | {row['wins']} | {row['losses']} | "
                     f"{row['ties']} | {100*row['accuracy_delta']:+.2f} | {row['paired_exact_p_value_two_sided']:.4f} | "
                     f"{row['holm_adjusted_p_value']:.4f} |")
    lines += ["", "## Interpretation and provenance", "",
              "A higher observed score does not establish general superiority. Nonsignificance does not establish equivalence. "
              "This targeted synthetic suite has no new natural-text holdout. Repeated stochastic responses, harder independent tasks "
              "and equal-budget controls remain needed. Typed extraction is gold-blind; references are used only for offline scoring. "
              "The historical QA metric and reports were not rewritten.", "",
              "The source snapshot, result files, scoring policy, manifest and current analysis code hashes are retained in summary.json. "
              "The run manifest records frozen inference source hashes. Missing provider resources remain unknown. "
              "A successful full-context fallback is permitted; a recorded verification/fallback error cannot score as correct.", "",
              "[Per-item data](per_item.csv) · [Method totals](method_summary.csv) · [Machine-readable analysis](summary.json)", ""]
    lines += [f"![{Path(name).stem.replace('_', ' ')}]({name})\n" for name in figures]
    (output_dir / "analysis.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    payload = args.dataset.read_bytes()
    dataset_sha256 = digest(payload)
    manifest = json.loads(args.run_manifest.read_text(encoding="utf-8"))
    runs, paths = select_runs(args.run_manifest.parent, args.run_manifest)
    report, rows = build_analysis(json.loads(payload), runs, manifest, dataset_sha256)
    source_paths = [Path(__file__), Path(task_scoring.__file__),
                    Path(__file__).with_name("analyze_detailed.py")]
    report.update(run_id=manifest.get("run_id"), dataset_sha256=dataset_sha256,
                  source_files=[{"condition": c, "path": str(path), "sha256": digest(path.read_bytes())}
                                for c, path in zip(CONDITIONS, paths)],
                  run_manifest={key: manifest[key] for key in
                                ("run_id", "split", "status", "dataset_sha256", "source_sha256", "method_order",
                                 "started_at", "completed_at", "scoring_policy") if key in manifest},
                  analysis_provenance={"created_at": datetime.now(timezone.utc).isoformat(),
                      "run_manifest_sha256": digest(args.run_manifest.read_bytes()),
                      "source_sha256": {path.name: digest(path.read_bytes()) for path in source_paths}})
    report["run_manifest"]["profile"] = {key: value for key, value in manifest.get("profile", {}).items()
                                         if key in PUBLIC_PROFILE_KEYS}
    source_inputs = {args.dataset.resolve(), args.run_manifest.resolve(), *(p.resolve() for p in paths)}
    if any((args.output_dir / name).resolve() in source_inputs
           for name in ("summary.json", "per_item.csv", "method_summary.csv", "analysis.md")):
        raise ValueError("Analysis output must not overwrite an input artifact.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    figures = create_figures(report, rows, args.output_dir)
    report["figures"] = figures
    write_artifacts(report, rows, args.output_dir, figures)
    print(json.dumps({"run_id": report["run_id"], "methods": report["methods"],
                      "analysis": str(args.output_dir / "analysis.md")}, indent=2))
    return report


if __name__ == "__main__":
    main()
