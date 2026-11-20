"""Audit matched compact benchmarks and export thesis figures without API calls.

Run selection is deliberately strict: use a manifest, or leave exactly one run
per condition in --runs-dir. No examples or failed executions are filtered out.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from experiments.compare_aggregation import paired_comparison
from experiments.compare_runs import compare_runs
from src.qa_metrics import score_strict_qa
from src.scoring import clean_extracted_text, extract_boxed_answer, extract_labeled_answer

CONDITIONS = ("baseline_rlm", "baseline_rsa_long_context", "combined")
LABELS = {"baseline_rlm": "RLM", "baseline_rsa_long_context": "RSA", "combined": "Combined"}
COLORS = ("#2878A5", "#D48A25", "#7954A2")
FAMILY_LABELS = {"single_needle": "Single needle", "multi_needle": "Multiple needles",
                 "variable_tracking": "Variable tracking", "aggregation": "Aggregation",
                 "real_qa": "Real-text QA"}
PUBLIC_MANIFEST_KEYS = ("status", "run_id", "split", "dataset_sha256", "source_sha256", "profile",
                        "started_at", "completed_at")
PUBLIC_PROFILE_KEYS = (
    "MODEL_PROVIDER", "GROQ_MODEL_NAME", "GROQ_REASONING_EFFORT", "ALLOW_CROSS_PROVIDER_FALLBACK",
    "MODEL_MAX_COMPLETION_TOKENS", "MODEL_MAX_INPUT_CHARACTERS", "MODEL_MAX_REQUEST_TOKEN_BOUND",
    "POPULATION_SIZE", "AGGREGATION_K", "NUM_ROUNDS", "AGGREGATION_OUTPUTS_PER_ROUND",
    "AGGREGATION_TEMPERATURE", "AGGREGATION_SEED", "CONSENSUS_GUARD_MIN_VOTES",
    "NIM_MAX_CONCURRENCY", "NIM_MIN_REQUEST_INTERVAL_SECONDS", "NIM_MAX_RETRIES",
    "RLM_MAX_ITERATIONS", "RLM_MAX_DEPTH", "RLM_MAX_CONCURRENT_SUBCALLS",
    "CONFIRM_LARGE_RUN", "MAX_EXAMPLES_PER_RUN",
)
ORDERED_LIST_SCORING_VERSION = "posthoc-ordered-three-v-identifiers-v1"
RESOURCE_NOTE = (
    "Token totals are provider-reported usage retained by the runners, not tokenizer estimates. "
    "Combined proxy token totals are already included in RLM usage and are never added twice. "
    "Recorded upstream calls replace each proxy call with its recorded upstream attempts. "
    "Direct-client retries and usage from failed RLM trajectories may be absent; these are recorded "
    "costs, not a complete billing audit. Latency includes pacing, retries and provider time."
)


def _ordered_list_tokens(text: str) -> tuple[str, ...] | None:
    """Extract a whole answer without consulting gold, then require three IDs.

    Only a bare list or an entire standard answer wrapper is accepted. Looking
    for an answer substring inside prose could accidentally accept negation.
    """
    text = text.strip()
    if not text or "```" in text or text.startswith(("Error:", "[ERROR:")):
        return None
    boxed = extract_boxed_answer(text)
    labeled = extract_labeled_answer(text)
    if boxed is not None:
        if re.fullmatch(r"\$?\\boxed\{[^{}]+\}\$?", text) is None:
            return None
        text = boxed
    elif labeled is not None:
        wrapper = re.fullmatch(r"(?:\*\*)?(?:final answer|answer)\s*:\s*(?:\*\*)?\s*(.+)",
                               text, flags=re.IGNORECASE | re.DOTALL)
        if wrapper is None or clean_extracted_text(wrapper.group(1)) != labeled:
            return None
        text = labeled
    match = re.fullmatch(r"(V[0-9]{6})\s*,\s*(V[0-9]{6})\s*,\s*(V[0-9]{6})", text,
                         flags=re.IGNORECASE)
    return tuple(value.casefold() for value in match.groups()) if match else None


def ordered_list_exact(prediction: str, references: list[str]) -> bool:
    """Post-hoc ordered exact match: comma whitespace never joins identifiers."""
    expected = [_ordered_list_tokens(reference) for reference in references]
    if not expected or any(value is None for value in expected):
        raise ValueError("Ordered-list diagnostic requires exactly three V-six-digit reference identifiers.")
    actual = _ordered_list_tokens(prediction)
    return actual is not None and actual in expected


def _ordered_diagnostic(rows: list[dict]) -> dict:
    methods = {}
    for condition in CONDITIONS:
        all_rows = [row for row in rows if row["condition"] == condition]
        selected = [row for row in all_rows if row["dataset_family"] == "multi_needle"]
        count = len(selected)
        primary = sum(row["strict_correct"] for row in selected)
        ordered = sum(row["ordered_list_correct"] for row in selected)
        task_aware = sum(row["ordered_list_correct"] if row["dataset_family"] == "multi_needle"
                         else row["strict_correct"] for row in all_rows)
        methods[condition] = {
            "num_multi_needle_examples": count, "primary_multi_correct": primary,
            "primary_multi_exact_match": primary / count if count else None,
            "ordered_list_correct": ordered, "ordered_list_exact_match": ordered / count if count else None,
            "promoted_item_ids": [row["id"] for row in selected if row["ordered_list_correct"] and not row["strict_correct"]],
            "demoted_item_ids": [row["id"] for row in selected if row["strict_correct"] and not row["ordered_list_correct"]],
            "num_examples": len(all_rows), "secondary_task_aware_correct": task_aware,
            "secondary_task_aware_exact_match": task_aware / len(all_rows),
            "primary_overall_exact_match": mean(row["strict_correct"] for row in all_rows),
        }
    return {"scoring_version": ORDERED_LIST_SCORING_VERSION,
            "status": "post_hoc_exploratory_not_predeclared_primary",
            "definition": "Exactly three V-six-digit identifiers, separated by ASCII commas with optional whitespace; case-insensitive and order-sensitive. Bare lists or entire standard answer wrappers only. Failures remain incorrect. Secondary task-aware accuracy replaces only multi-needle primary QA scores; all other primary scores are unchanged.",
            "interpretation": "Added after observing that SQuAD punctuation deletion joins comma-adjacent identifiers. This diagnostic is disclosed separately, has no new significance tests, and does not replace the frozen primary results. Token F1 is order-insensitive and cannot validate requested list order.",
            "methods": methods}


def wilson_interval(correct: int, count: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Binomial Wilson interval; descriptive here because tasks are fixed, not iid draws."""
    if count <= 0 or not 0 <= correct <= count:
        raise ValueError("Wilson interval requires 0 <= correct <= count and count > 0.")
    p = correct / count
    denominator = 1 + z * z / count
    centre = (p + z * z / (2 * count)) / denominator
    half = z * math.sqrt(p * (1 - p) / count + z * z / (4 * count * count)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def holm_adjust(p_values: dict[str, float]) -> dict[str, float]:
    """Holm familywise adjustment across the explicitly supplied hypothesis set."""
    ordered = sorted(p_values, key=p_values.get)
    result = {}
    previous = 0.0
    for rank, name in enumerate(ordered):
        p = p_values[name]
        if not 0 <= p <= 1:
            raise ValueError("p-values must lie between zero and one.")
        previous = max(previous, min(1.0, p * (len(ordered) - rank)))
        result[name] = previous
    return result


def select_runs(runs_dir: Path, manifest_path: Path | None = None) -> tuple[list[dict], list[Path]]:
    paths = []
    if manifest_path:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if set(manifest.get("runs", {})) != set(CONDITIONS):
            raise ValueError("Run manifest must select exactly the three expected conditions.")
        for condition in CONDITIONS:
            value = manifest["runs"][condition]
            if not isinstance(value, str):
                raise ValueError("Each manifest runs value must be a filename string.")
            path = Path(value)
            candidates = [path] if path.is_absolute() else [Path.cwd() / path, manifest_path.parent / path]
            selected = next((candidate.resolve() for candidate in candidates if candidate.is_file()), None)
            if selected is None:
                raise ValueError(f"Selected run does not exist: {value}")
            paths.append(selected)
    else:
        for condition in CONDITIONS:
            candidates = sorted(runs_dir.glob(f"{condition}_*.json"))
            if len(candidates) != 1:
                raise ValueError(f"Expected exactly one {condition} run, found {len(candidates)}; use --run-manifest.")
            paths.append(candidates[0])
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    if [run.get("condition") for run in runs] != list(CONDITIONS):
        raise ValueError("Selected files do not match the manifest conditions.")
    return runs, paths


def _usage_totals(usage: dict) -> dict:
    models = usage.get("model_usage_summaries", {})
    return {
        "recorded_prompt_tokens": sum(stats.get("total_input_tokens", 0) for stats in models.values()),
        "recorded_completion_tokens": sum(stats.get("total_output_tokens", 0) for stats in models.values()),
        "recorded_client_calls": sum(stats.get("total_calls", 0) for stats in models.values()),
        "proxy_client_calls": sum(stats.get("total_calls", 0) for name, stats in models.items()
                                  if "via-aggregator" in name),
    }


def _resources(run: dict) -> dict:
    totals = _usage_totals(run.get("summary", {}).get("tokens", {}))
    proxy = run.get("summary", {}).get("proxy", {}) or {}
    if run["condition"] == "combined":
        # Each client-side proxy call stands for a population of upstream calls.
        proxy_calls = totals["proxy_client_calls"]
        attempts = proxy.get("physical_attempts", proxy.get("upstream_calls"))
        calls = totals["recorded_client_calls"] - proxy_calls + attempts if attempts is not None else None
    elif run["condition"] == "baseline_rsa_long_context":
        attempts = [completion.get("physical_attempts", len(completion.get("attempt_history", [])))
                    for row in run["examples"] for completion in row.get("completions", [])]
        calls = sum(attempts) if attempts else totals["recorded_client_calls"]
    else:
        calls = totals["recorded_client_calls"]
    return {**totals, "recorded_total_tokens": totals["recorded_prompt_tokens"] + totals["recorded_completion_tokens"],
            "recorded_upstream_calls": calls, "coverage_note": RESOURCE_NOTE}


def summarize(rows: list[dict]) -> dict:
    count = len(rows)
    correct = sum(row["strict_correct"] for row in rows)
    low, high = wilson_interval(correct, count)
    elapsed = [row["elapsed_seconds"] for row in rows]
    return {"num_examples": count, "correct": correct, "strict_exact_match": correct / count,
            "token_f1": mean(row["token_f1"] for row in rows), "wilson_95_low": low, "wilson_95_high": high,
            "failures": sum(row["execution_failed"] for row in rows),
            "mean_elapsed_seconds": mean(elapsed), "median_elapsed_seconds": median(elapsed)}


def build_analysis(dataset: list[dict], runs: list[dict], dataset_sha256: str | None = None) -> tuple[dict, list[dict]]:
    """Validate before joining source-only dimensions to freshly rescored predictions."""
    comparison = compare_runs(runs)
    ids = [row["id"] for row in dataset]
    if not dataset or len(set(ids)) != len(ids):
        raise ValueError("Dataset must contain unique, nonempty examples.")
    if [row["id"] for row in runs[0]["examples"]] != ids:
        raise ValueError("Run selection does not cover the complete ordered dataset; partial runs cannot be reported.")
    required = ("provider", "model", "benchmark_sha256", "scoring_version", "max_completion_tokens", "max_input_characters")
    for key in required:
        if any(run.get("run_config", {}).get(key) is None for run in runs):
            raise ValueError(f"Missing configuration fingerprint: {key}")
    for key in ("max_request_token_bound",):
        if len({json.dumps(run["run_config"].get(key), sort_keys=True) for run in runs}) != 1:
            raise ValueError(f"Run configuration differs: {key}")
        comparison["shared_config"][key] = runs[0]["run_config"].get(key)
    if dataset_sha256 and any(run["run_config"]["benchmark_sha256"] != dataset_sha256 for run in runs):
        raise ValueError("Selected dataset bytes do not match the run benchmark_sha256 fingerprint.")
    tidy = []
    for condition, run in zip(CONDITIONS, runs):
        for source, row in zip(dataset, run["examples"]):
            for key in ("question", "answer"):
                if row[key] != source[key]:
                    raise ValueError(f"Dataset reference differs: {source['id']} {key}")
            aliases = source.get("answer_aliases") or [source["answer"]]
            if (row.get("answer_aliases") or [row["answer"]]) != aliases:
                raise ValueError(f"Dataset answer aliases differ: {source['id']}")
            elapsed = row.get("elapsed_seconds")
            if not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed) or elapsed < 0:
                raise ValueError(f"Invalid elapsed_seconds: {condition} {source['id']}")
            score = score_strict_qa(row["prediction"], aliases)
            failed = bool(row.get("execution_failed") or row.get("error_type") or row.get("extraction_failed"))
            # A failed execution must stay a failure even if stale text resembles gold.
            if failed:
                score.update(strict_correct=False, token_f1=0.0)
            for key in ("dataset_family", "context_words", "nominal_context_words", "depth_fraction"):
                if key not in source:
                    raise ValueError(f"Missing dataset dimension {key}: {source['id']}")
            if source["context_words"] <= 0 or not 0 <= source["depth_fraction"] <= 1:
                raise ValueError(f"Invalid dataset length or depth: {source['id']}")
            measured_depth_field = next((key for key in ("actual_depth_fraction", "measured_depth_fraction")
                                         if source.get(key) is not None), None)
            measured_depth = source[measured_depth_field] if measured_depth_field else None
            if measured_depth is not None and (
                not isinstance(measured_depth, (int, float)) or not math.isfinite(measured_depth)
                or not 0 <= measured_depth <= 1
            ):
                raise ValueError(f"Invalid measured evidence depth: {source['id']}")
            per_item_usage = _usage_totals(row["usage"]) if "usage" in row else {}
            tidy.append({"condition": condition, "id": source["id"], "dataset_family": source["dataset_family"],
                         "context_words": source["context_words"], "nominal_context_words": source["nominal_context_words"],
                         "depth_fraction": source["depth_fraction"], "difficulty": source.get("difficulty", ""),
                         "actual_depth_fraction": measured_depth, "measured_depth_source_field": measured_depth_field,
                         "strict_correct": bool(score["strict_correct"]), "token_f1": score["token_f1"],
                         "ordered_list_correct": (False if failed else ordered_list_exact(row["prediction"], aliases))
                         if source["dataset_family"] == "multi_needle" else None,
                         "execution_failed": failed, "elapsed_seconds": elapsed,
                         "recorded_prompt_tokens": per_item_usage.get("recorded_prompt_tokens"),
                         "recorded_completion_tokens": per_item_usage.get("recorded_completion_tokens"),
                         "prediction": row["prediction"], "answer": row["answer"],
                         "rlm_subcalls": row.get("rlm_subcalls"),
                         "selected_full_context": row.get("selected_full_context"),
                         "full_context_fallback": row.get("full_context_fallback")})
    families = list(dict.fromkeys(row["dataset_family"] for row in dataset))
    grouped = defaultdict(list)
    for row in tidy:
        grouped[(row["condition"], row["dataset_family"])].append(row)
    methods = {condition: {**summarize([row for row in tidy if row["condition"] == condition]),
                            **_resources(run)} for condition, run in zip(CONDITIONS, runs)}
    by_family = {family: {condition: summarize(grouped[(condition, family)]) for condition in CONDITIONS}
                 for family in families}
    paired = {}
    # Rescore outcomes from tidy rows, including the execution-failure override.
    # The shared comparator validates matching but its scored outcomes are not
    # used here: a stale answer can match gold even on an explicitly failed row.
    for family in ["overall", *families]:
        for baseline in CONDITIONS[:2]:
            combined = [row["strict_correct"] for row in tidy if row["condition"] == "combined"
                        and (family == "overall" or row["dataset_family"] == family)]
            control = [row["strict_correct"] for row in tidy if row["condition"] == baseline
                       and (family == "overall" or row["dataset_family"] == family)]
            key = f"{family}:combined_vs_{baseline}"
            paired[key] = {"dataset_family": family, "baseline": baseline,
                           **paired_comparison(combined, control), "num_examples": len(combined)}
    adjusted = holm_adjust({key: value["paired_exact_p_value_two_sided"] for key, value in paired.items()})
    for key, p in adjusted.items():
        paired[key]["holm_adjusted_p_value"] = p
    cells = []
    for dimensions in (("nominal_context_words",), ("depth_fraction",),
                       ("nominal_context_words", "depth_fraction"), ("dataset_family", "nominal_context_words")):
        subsets = defaultdict(list)
        for row in tidy:
            subsets[(row["condition"], *(row[key] for key in dimensions))].append(row)
        cells.extend({"dimensions": list(dimensions), "condition": key[0],
                      **dict(zip(dimensions, key[1:])), **summarize(rows)} for key, rows in subsets.items())
    report = {"num_examples": len(dataset), "families": families, "shared_config": comparison["shared_config"],
              "methods": methods, "by_family": by_family, "paired_comparisons": paired,
              "holm_hypothesis_count": len(paired), "cells": cells,
              "protocol_issues": comparison["protocol_issues"],
              "posthoc_ordered_list_diagnostic": _ordered_diagnostic(tidy),
              "resource_note": RESOURCE_NOTE,
              "interpretation": "One stochastic run per method on fixed compact adaptations. Every selected item, including failures, remains in each denominator. Descriptive Wilson intervals are not evidence of iid sampling; exact paired tests and Holm adjustment do not establish broad generalization. Length, depth and difficulty cells are descriptive and may be confounded."}
    return report, tidy


def create_figures(report: dict, rows: list[dict], output_dir: Path) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.colors import ListedColormap
    from matplotlib.ticker import PercentFormatter

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titleweight": "bold", "figure.facecolor": "white"})
    families = report["families"]
    methods = [report["methods"][condition] for condition in CONDITIONS]
    files = []

    def save(fig, stem, note):
        fig.text(0.015, 0.012, note, fontsize=8, color="#4B5563", va="bottom")
        fig.tight_layout(rect=(0, 0.09, 1, 1))
        name = stem + ".png"
        fig.savefig(output_dir / name, dpi=240, bbox_inches="tight")
        plt.close(fig)
        files.append(name)

    def percent_axis(ax):
        ax.set_ylim(0, 1.12)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis="y", alpha=0.18)
        ax.set_axisbelow(True)

    def matrix(ax, values, counts, xlabels, ylabels, title):
        array = np.ma.masked_invalid(np.asarray(values, dtype=float))
        palette = plt.get_cmap("YlGnBu").with_extremes(bad="#E5E7EB")
        plotted = ax.imshow(array, vmin=0, vmax=1, cmap=palette, aspect="auto")
        ax.set_xticks(range(len(xlabels)), xlabels)
        ax.set_yticks(range(len(ylabels)), ylabels)
        ax.set_title(title)
        for y, row in enumerate(values):
            for x, value in enumerate(row):
                label = f"{value:.0%}\nn={counts[y][x]}" if math.isfinite(value) else "No data"
                ax.text(x, y, label, ha="center", va="center", fontsize=9,
                        color="white" if math.isfinite(value) and value > 0.65 else "#111827")
        return plotted

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.7))
    for index, metric in enumerate(("strict_exact_match", "token_f1")):
        values = [method[metric] for method in methods]
        bars = axes[index].bar([LABELS[name] for name in CONDITIONS], values, color=COLORS)
        if index == 0:
            axes[index].errorbar(range(3), values,
                                yerr=[[value - method["wilson_95_low"] for value, method in zip(values, methods)],
                                      [method["wilson_95_high"] - value for value, method in zip(values, methods)]],
                                fmt="none", color="#1F2937", capsize=5)
            for x, (value, method) in enumerate(zip(values, methods)):
                axes[index].text(x, method["wilson_95_high"] + 0.025, f"{value:.1%}", ha="center", va="bottom")
        else:
            axes[index].bar_label(bars, labels=[f"{value:.1%}" for value in values], padding=4)
        percent_axis(axes[index])
        axes[index].set_title("Strict exact match\nDescriptive 95% Wilson interval" if index == 0 else "Mean token F1")
    save(fig, "01_overall_accuracy", f"Same {report['num_examples']} items per method; failed executions count as incorrect. One run per method.")

    fig, axes = plt.subplots(1, 2, figsize=(12, max(4.5, len(families) * 0.8 + 1)))
    for ax, metric, title in zip(axes, ("strict_exact_match", "token_f1"), ("Exact match by task family", "Token F1 by task family")):
        values = [[report["by_family"][family][condition][metric] for condition in CONDITIONS] for family in families]
        counts = [[report["by_family"][family][condition]["num_examples"] for condition in CONDITIONS] for family in families]
        matrix(ax, values, counts, [LABELS[name] for name in CONDITIONS],
               [FAMILY_LABELS.get(family, family) for family in families], title)
    save(fig, "02_family_method_matrix", "Cells show observed proportions and sample sizes. Small cells have substantial uncertainty; no interpolation.")

    lengths = sorted({row["nominal_context_words"] for row in rows})
    depths = sorted({row["depth_fraction"] for row in rows})
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for ax, condition in zip(axes, CONDITIONS):
        values, counts = [], []
        for depth in depths:
            value_row, count_row = [], []
            for length in lengths:
                selected = [row for row in rows if row["condition"] == condition
                            and row["depth_fraction"] == depth and row["nominal_context_words"] == length]
                value_row.append(mean(row["strict_correct"] for row in selected) if selected else float("nan"))
                count_row.append(len(selected))
            values.append(value_row)
            counts.append(count_row)
        matrix(ax, values, counts, [str(length) for length in lengths], [f"{depth:.0%}" for depth in depths], LABELS[condition])
        ax.set_xlabel("Nominal context words")
        ax.set_ylabel("Assigned evidence depth")
    save(fig, "03_depth_length_method", "Exact match across families. Depth denotes the dataset's assigned evidence location; distributed evidence can span the context.")

    fig, axes = plt.subplots(1, 3, figsize=(13, max(4.5, len(families) * 0.8 + 1)))
    for ax, condition in zip(axes, CONDITIONS):
        values, counts = [], []
        for family in families:
            values_row, counts_row = [], []
            for length in lengths:
                selected = [row for row in rows if row["condition"] == condition
                            and row["dataset_family"] == family and row["nominal_context_words"] == length]
                values_row.append(mean(row["strict_correct"] for row in selected) if selected else float("nan"))
                counts_row.append(len(selected))
            values.append(values_row)
            counts.append(counts_row)
        matrix(ax, values, counts, [str(length) for length in lengths],
               [FAMILY_LABELS.get(family, family) for family in families], LABELS[condition])
        ax.set_xlabel("Nominal context words")
    save(fig, "04_family_length_method", "Strict exact match. Actual context lengths are preserved in per_item.csv; nominal lengths are construction targets.")

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for ax, metric, xlabel in zip(axes, ("mean_elapsed_seconds", "recorded_total_tokens", "recorded_upstream_calls"),
                                  ("Mean elapsed seconds / item", "Recorded tokens / item", "Recorded upstream calls / item")):
        for method_index, (condition, color) in enumerate(zip(CONDITIONS, COLORS)):
            method = report["methods"][condition]
            value = method[metric]
            if value is None:
                continue
            if metric != "mean_elapsed_seconds":
                value /= method["num_examples"]
            ax.scatter(value, method["strict_exact_match"], color=color, s=95, label=LABELS[condition],
                       marker=("o", "s", "D")[method_index], alpha=0.85)
            offset = ((-7, -17), (7, 9), (7, 9))[method_index]
            ax.annotate(LABELS[condition], (value, method["strict_exact_match"]), xytext=offset,
                        textcoords="offset points", fontsize=8, ha="right" if method_index == 0 else "left")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Strict exact match")
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylim(0, 1.15)
        ax.margins(x=0.22)
        ax.set_xlim(left=0)
        ax.grid(alpha=0.18)
    save(fig, "05_accuracy_resource_tradeoff", "Recorded resource usage can omit direct retries and failed RLM usage. Proxy tokens are counted once. Latency includes quota pacing.")

    fig, axes = plt.subplots(1, 2, figsize=(12, max(4.5, len(families) * 0.65 + 1)))
    for ax, baseline in zip(axes, CONDITIONS[:2]):
        selections = [report["paired_comparisons"][f"{family}:combined_vs_{baseline}"] for family in ["overall", *families]]
        left = [0] * len(selections)
        for metric, color, label in (("wins", "#3E8B68", "Combined correct only"), ("ties", "#B7C1CC", "Same correctness"),
                                     ("losses", "#C96357", "Baseline correct only")):
            values = [selection[metric] for selection in selections]
            ax.barh(range(len(selections)), values, left=left, color=color, label=label)
            left = [a + b for a, b in zip(left, values)]
        ax.set_yticks(range(len(selections)), ["Overall", *(FAMILY_LABELS.get(family, family) for family in families)])
        ax.invert_yaxis()
        ax.set_title(f"Combined vs {LABELS[baseline]}")
        ax.set_xlabel("Paired items")
        ax.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    save(fig, "06_paired_outcomes", "All items retained. Exact paired McNemar p-values and Holm adjustment across overall + family comparisons are in analysis.md.")

    ids = [row["id"] for row in rows if row["condition"] == CONDITIONS[0]]
    matrix_values = [[int(next(row for row in rows if row["id"] == item and row["condition"] == condition)["strict_correct"])
                      for condition in CONDITIONS] for item in ids]
    fig, ax = plt.subplots(figsize=(9, max(6, len(ids) * 0.24)))
    ax.imshow(matrix_values, vmin=0, vmax=1, cmap=ListedColormap(["#EDD6D0", "#3E8B68"]), aspect="auto")
    ax.set_xticks(range(3), [LABELS[condition] for condition in CONDITIONS])
    ax.set_yticks(range(len(ids)), ids, fontsize=7)
    for index, item in enumerate(ids):
        for column, condition in enumerate(CONDITIONS):
            row = next(row for row in rows if row["id"] == item and row["condition"] == condition)
            if row["execution_failed"]:
                ax.text(column, index, "X", color="#7F1D1D", ha="center", va="center", fontweight="bold")
    ax.set_title("Per-item exact matches and failures")
    save(fig, "07_item_outcomes", "Green = exact match; pale = incorrect; X = execution failure. Rows retain dataset order.")
    diagnostic = report["posthoc_ordered_list_diagnostic"]
    if "multi_needle" in families:
        fig, ax = plt.subplots(figsize=(8, 4.7))
        for offset, key, label, color in ((-0.19, "primary_multi_exact_match", "Frozen primary QA EM", "#A9B6C4"),
                                          (0.19, "ordered_list_exact_match", "Post-hoc ordered-list exact", "#2878A5")):
            values = [diagnostic["methods"][condition][key] for condition in CONDITIONS]
            bars = ax.bar([index + offset for index in range(3)], values, width=0.36, color=color, label=label)
            ax.bar_label(bars, labels=[f"{value:.1%}" for value in values], padding=3)
        ax.set_xticks(range(3), [LABELS[condition] for condition in CONDITIONS])
        percent_axis(ax)
        ax.set_title("Multiple needles: primary and post-hoc format diagnostic")
        ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.10), ncol=2)
        count = diagnostic["methods"][CONDITIONS[0]]["num_multi_needle_examples"]
        save(fig, "08_posthoc_ordered_list_diagnostic", f"Same {count} multi-needle items. Post-hoc ordered parsing tolerates comma whitespace, preserves identifier order, and adds no significance tests.")
    return files


def write_artifacts(report: dict, rows: list[dict], output_dir: Path, figure_names: list[str]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (output_dir / "per_item.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# Compact multi-benchmark evaluation", "", report["interpretation"], "",
             f"{report['num_examples']} matched evaluation items across {len(report['families'])} task families.", "",
             "| Method | Exact match | Token F1 | Descriptive Wilson 95% | Failures | Mean seconds/item | Recorded tokens/item | Recorded calls/item |",
             "|---|---:|---:|---|---:|---:|---:|---:|"]
    for condition in CONDITIONS:
        value = report["methods"][condition]
        calls = value["recorded_upstream_calls"]
        tokens = value["recorded_total_tokens"]
        tokens_per_item = f"{tokens/value['num_examples']:.1f}" if tokens is not None else "unavailable"
        lines.append(f"| {LABELS[condition]} | {value['correct']}/{value['num_examples']} ({value['strict_exact_match']:.1%}) | "
                     f"{value['token_f1']:.1%} | {value['wilson_95_low']:.1%}–{value['wilson_95_high']:.1%} | "
                     f"{value['failures']} | {value['mean_elapsed_seconds']:.2f} | {tokens_per_item} | "
                     + (f"{calls/value['num_examples']:.2f} |" if calls is not None else "unavailable |"))
    lines += ["", "## Paired comparisons", "", "Wins mean Combined alone was correct; losses mean the baseline alone was correct. "
              "Ties include both-correct and both-incorrect items. Exact two-sided paired McNemar tests use only discordant pairs. "
              f"Holm adjustment covers the entire predefined set of {report['holm_hypothesis_count']} overall and family tests.", "",
              "| Family | Baseline | n | Wins | Losses | Ties | Accuracy delta | Exact p | Holm p |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for value in report["paired_comparisons"].values():
        lines.append(f"| {value['dataset_family']} | {LABELS[value['baseline']]} | {value['num_examples']} | "
                     f"{value['wins']} | {value['losses']} | {value['ties']} | {value['accuracy_delta']:+.1%} | "
                     f"{value['paired_exact_p_value_two_sided']:.4f} | {value['holm_adjusted_p_value']:.4f} |")
    lines += ["", "## Interpretation", ""]
    for baseline in CONDITIONS[:2]:
        paired = report["paired_comparisons"][f"overall:combined_vs_{baseline}"]
        direction = "higher" if paired["accuracy_delta"] > 0 else "lower" if paired["accuracy_delta"] < 0 else "equal"
        lines.append(f"Combined has {direction} strict accuracy than {LABELS[baseline]} in this run "
                     f"(difference {paired['accuracy_delta']:+.1%}; exact paired p={paired['paired_exact_p_value_two_sided']:.4f}, "
                     f"Holm p={paired['holm_adjusted_p_value']:.4f}).")
        lines.append("")
    lines += ["These are compact adaptations inspired by standard task families, not official full-length benchmark scores. "
              "The synthetic examples test controlled retrieval, tracking and aggregation; real-text QA adds natural language evidence. "
              "Inputs fit the verification budget, so success does not demonstrate long-context decomposition. "
              "The reasoning tasks match their hop structure or record count across the two length settings. "
              "Assigned depth can vary task difficulty, so depth comparisons remain descriptive and cannot isolate "
              "a causal placement effect.", "",
              "Assigned depth is a construction setting, not a guarantee that every evidence fact occurs at that percentile. "
              "Distributed evidence may span a block or several positions. Some designs also vary hop count or the "
              "count/sum operation with assigned depth, so the depth plots cannot isolate a lost-in-the-middle effect. "
              "Measured actual_depth_fraction values, where available, are retained in per_item.csv. "
              "The CSV column uses source actual_depth_fraction when present, otherwise measured_depth_fraction; "
              "measured_depth_source_field identifies which definition supplied each measurement. "
              "An assigned target percentile is never substituted for a missing measurement.", "",
              "Wilson intervals describe binomial sampling uncertainty under an iid assumption that is only approximate for "
              "this fixed, stratified corpus. One stochastic inference per item does not measure run-to-run variability. "
              "Independent replicas and repeated seeds are needed for stronger thesis claims.", "",
              RESOURCE_NOTE, "",
              f"Verification protocol issues recorded by the shared comparator: {len(report['protocol_issues'])}. "
              "The complete issue list is preserved in summary.json.", "", "## Task-family results", "",
              "| Family | Method | n | Exact match | Token F1 | Failures |", "|---|---|---:|---:|---:|---:|"]
    for family in report["families"]:
        for condition in CONDITIONS:
            value = report["by_family"][family][condition]
            lines.append(f"| {FAMILY_LABELS.get(family, family)} | {LABELS[condition]} | {value['num_examples']} | "
                         f"{value['strict_exact_match']:.1%} | {value['token_f1']:.1%} | {value['failures']} |")
    diagnostic = report["posthoc_ordered_list_diagnostic"]
    if "multi_needle" in report["families"]:
        lines += ["", "## Post-hoc ordered-list diagnostic", "", diagnostic["interpretation"], "",
                  diagnostic["definition"], "", f"Diagnostic scoring version: `{diagnostic['scoring_version']}`. "
                  "The implementation is identified by analysis_code_sha256. The frozen primary figures, paired tests "
                  "and p-values above retain the original QA scorer.", "",
                  "| Method | Multi-needle n | Primary QA EM | Post-hoc ordered-list exact | Primary overall EM | Secondary task-aware overall EM |",
                  "|---|---:|---:|---:|---:|---:|"]
        for condition in CONDITIONS:
            value = diagnostic["methods"][condition]
            lines.append(f"| {LABELS[condition]} | {value['num_multi_needle_examples']} | "
                         f"{value['primary_multi_exact_match']:.1%} | {value['ordered_list_exact_match']:.1%} | "
                         f"{value['primary_overall_exact_match']:.1%} | {value['secondary_task_aware_exact_match']:.1%} |")
        lines += ["", "Per-item diagnostic results appear in ordered_list_correct in per_item.csv; non-list tasks are blank. "
                  "Promoted and demoted item IDs are retained in summary.json. No new hypothesis tests are computed."]
    lines += ["", "## Reproducibility", "", "The source dataset hash, matched run settings, metrics-file hashes, "
              "current analysis-code hash, all observed grouping cells and rescores are retained in summary.json. "
              "When an explicit run manifest is supplied, its public metadata and frozen inference-source hashes "
              "are preserved separately from analysis_code_sha256, which identifies the code actually used for this analysis. "
              "per_item.csv contains the source "
              "dimensions and predictions. Missing per-item token measurements are blank, never filled with estimates.", "",
              "## Figures", ""]
    lines.extend(f"![{name.removesuffix('.png').replace('_', ' ')}]({name})\n" for name in figure_names)
    (output_dir / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    gallery = ["# Multi-benchmark thesis figures", "", "[Full analysis](analysis.md) · [Summary data](summary.json) · [Per-item CSV](per_item.csv)", ""]
    gallery.extend(f"![{name.removesuffix('.png').replace('_', ' ')}]({name})\n" for name in figure_names)
    (output_dir / "index.md").write_text("\n".join(gallery) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/multibench_eval.json"))
    parser.add_argument("--runs-dir", type=Path, default=Path("results/metrics/multibench_eval"))
    parser.add_argument("--run-manifest", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("results/graphs/multibench_eval"))
    args = parser.parse_args()
    payload = args.dataset.read_bytes()
    dataset = json.loads(payload)
    runs, paths = select_runs(args.runs_dir, args.run_manifest)
    dataset_hash = hashlib.sha256(payload).hexdigest()
    report, rows = build_analysis(dataset, runs, dataset_hash)
    report["dataset"] = {"path": str(args.dataset), "sha256": dataset_hash}
    report["source_files"] = [{"condition": run["condition"], "path": str(path),
                               "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for run, path in zip(runs, paths)]
    report["analysis_code_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if args.run_manifest:
        manifest_bytes = args.run_manifest.read_bytes()
        manifest = json.loads(manifest_bytes)
        public_manifest = {key: manifest[key] for key in PUBLIC_MANIFEST_KEYS if key in manifest}
        if "profile" in public_manifest:
            public_manifest["profile"] = {key: manifest["profile"][key] for key in PUBLIC_PROFILE_KEYS
                                          if key in manifest["profile"]}
        report["run_manifest"] = {"path": str(args.run_manifest),
                                  "sha256": hashlib.sha256(manifest_bytes).hexdigest(), **public_manifest}
    figures = create_figures(report, rows, args.output_dir)
    write_artifacts(report, rows, args.output_dir, figures)
    print(json.dumps({"num_examples": report["num_examples"], "families": report["families"],
                      "figures": figures, "analysis": str(args.output_dir / "analysis.md")}, indent=2))


if __name__ == "__main__":
    main()
