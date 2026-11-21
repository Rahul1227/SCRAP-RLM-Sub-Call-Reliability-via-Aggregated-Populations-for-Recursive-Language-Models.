"""Offline compact_eval resource report. No model, network, or experiment calls.

Run from any directory with the thesis Python environment. Only this report's
directory is written; the original dataset, runs, code and figures stay intact.
"""

import csv
import hashlib
import html
import json
import math
import os
from pathlib import Path
from statistics import mean
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLCONFIGDIR", str(OUT / ".matplotlib"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np

from experiments.compare_runs import compare_runs
from src.efficiency import build_efficiency_report
from src.qa_metrics import score_strict_qa

CONDITIONS = ("baseline_rlm", "baseline_rsa_long_context", "combined")
LABELS = ("RLM", "RSA", "Combined")
COLORS = ("#2878A5", "#D48A25", "#7954A2")
FILES = (
    "baseline_rlm_2026-11-14_19-12-58.json",
    "baseline_rsa_long_context_2026-11-14_19-16-04.json",
    "combined_2026-11-14_19-20-39.json",
)
RATE_SOURCE = ROOT / "results/graphs/multibench_eval/single_eval_2026-11-17/summary.json"
NOTE = "12 fixed compact QA items | saved 14 Nov results | offline reanalysis | no new inference"
FIGURES = []


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def total(values):
    values = list(values)
    return sum(values) if values and all(v is not None for v in values) else None


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def csv_file(name, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with (OUT / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                          for k, v in row.items()} for row in rows)


def save(fig, name, title, caption):
    fig.suptitle(title, fontsize=15 if "\n" in title else 16, fontweight="bold")
    fig.text(.02, .025, caption.replace("$", r"\$"), fontsize=9, color="#475569", wrap=True)
    top = .77 if name == "13_recorded_multibench_accuracy.png" else (.88 if "\n" in title else .92)
    fig.tight_layout(rect=(0, .10, 1, top))
    fig.savefig(OUT / name, dpi=170, facecolor="white")
    plt.close(fig)
    FIGURES.append({"file": name, "title": title, "caption": caption})


def bars(ax, values, title, fmt="{:,.0f}"):
    ax.bar(LABELS, values, color=COLORS, width=.6)
    ax.set_title(title, fontsize=12)
    upper = max(values) if max(values) else 1
    ax.set_ylim(0, upper * 1.25)
    for i, value in enumerate(values):
        ax.text(i, value + upper * .035, fmt.format(value), ha="center", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=.18)
    ax.set_axisbelow(True)


def roots_from_trajectories(condition, examples, path):
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    iterations = [record for record in records if record.get("type") == "iteration"]
    # These particular historical trajectories contain one root iteration for
    # each question. Refuse to infer an allocation if that identity changes.
    if len(iterations) != len(examples):
        raise ValueError(f"Cannot recover root calls by item for {condition}")
    for raw, record in zip(examples, iterations):
        if raw["question"] not in json.dumps(record["prompt"], ensure_ascii=False):
            raise ValueError("Trajectory question alignment failed")
    return [1] * len(examples)


def build():
    dataset_path = ROOT / "data/compact_qa_eval.json"
    run_dir = ROOT / "results/metrics/compact_eval"
    paths = [run_dir / name for name in FILES]
    comparison_path = run_dir / "three_way_comparison.json"
    frozen_path = run_dir / "method_manifest.json"
    log_paths = {
        "baseline_rlm": ROOT / "results/logs/compact_eval/baseline_rlm_2026-11-14_19-12-58_87cc6b39.jsonl",
        "combined": ROOT / "results/logs/compact_eval/combined_rlm_proxy_2026-11-14_19-20-39_a6dde38c.jsonl",
    }
    source_paths = [dataset_path, *paths, comparison_path, frozen_path, RATE_SOURCE, *log_paths.values(),
                    ROOT / "src/qa_metrics.py", ROOT / "src/efficiency.py", ROOT / "experiments/compare_runs.py"]
    before = {str(path.relative_to(ROOT)): sha(path) for path in source_paths}
    dataset = json.loads(dataset_path.read_bytes())
    runs = [json.loads(path.read_bytes()) for path in paths]
    frozen = json.loads(frozen_path.read_bytes())
    old = json.loads(comparison_path.read_bytes())
    if sha(dataset_path) != frozen["method"]["benchmark_sha256"] or len(dataset) != 12:
        raise ValueError("Original frozen compact dataset mismatch")
    scorer_hash = next(v for k, v in frozen["source_sha256"].items()
                       if k.replace("\\", "/") == "src/qa_metrics.py")
    if sha(ROOT / "src/qa_metrics.py") != scorer_hash:
        raise ValueError("Original primary scorer source changed")
    comparison = compare_runs(runs)
    if comparison["protocol_issues"]:
        raise ValueError("Unexpected historical verification protocol issue")
    pricing = json.loads(RATE_SOURCE.read_bytes())["resources"]["pricing"]
    input_rate, output_rate = pricing["input_usd_per_million"], pricing["output_usd_per_million"]
    tidy = []
    for condition, run in zip(CONDITIONS, runs):
        if run["run_config"]["benchmark_sha256"] != sha(dataset_path):
            raise ValueError("Run input fingerprint mismatch")
        if [r["id"] for r in run["examples"]] != [r["id"] for r in dataset]:
            raise ValueError("Incomplete or reordered historical input")
        roots = roots_from_trajectories(condition, run["examples"], log_paths[condition]) if condition in log_paths else [0] * 12
        previous = {}
        for source, raw, root_calls in zip(dataset, run["examples"], roots):
            for key in ("question", "answer", "answer_aliases", "context_sha256"):
                if raw.get(key) != source.get(key):
                    raise ValueError(f"Frozen task/reference mismatch: {condition} {source['id']} {key}")
            if hashlib.sha256(source["context"].encode()).hexdigest() != source["context_sha256"]:
                raise ValueError("Context fingerprint mismatch")
            score = score_strict_qa(raw["prediction"], source["answer_aliases"])
            failed = bool(raw.get("execution_failed") or raw.get("error_type") or raw.get("extraction_failed"))
            exact = bool(score["strict_correct"]) and not failed
            saved = next(row for row in old["examples"] if row["id"] == source["id"])
            if exact != saved["strict_correct"][condition]:
                raise ValueError("Reanalysis would change the original primary outcome")
            row = {"condition": condition, "id": source["id"], "question": source["question"],
                   "answer": source["answer"], "answer_aliases": source["answer_aliases"],
                   "prediction": raw["prediction"], "strict_correct": exact,
                   "token_f1": score["token_f1"] if not failed else 0.0,
                   "execution_failed": failed, "elapsed_seconds": raw["elapsed_seconds"],
                   "context_words": source["context_words"], "context_utf8_bytes": source["context_utf8_bytes"],
                   "source_title": source["source_title"], "root_logical_calls": root_calls,
                   "direct_verifier_calls": int(raw.get("rlm_subcalls", 0)) if condition == "baseline_rlm" else 0,
                   "aggregation_logical_calls": 0, "aggregation_physical_attempts": None,
                   "aggregation_retry_attempts": None, "total_physical_attempts": None,
                   "prompt_tokens": None, "completion_tokens": None, "total_tokens": None,
                   "proxy_prompt_tokens": None, "proxy_completion_tokens": None,
                   "estimated_usd": None, "verification_attempts": raw.get("verification_attempts"),
                   "evidence_characters": raw.get("evidence_characters"),
                   "selected_full_context": raw.get("selected_full_context"),
                   "full_context_fallback": raw.get("full_context_fallback"),
                   "root_retry_attempts": None, "provider_queue_seconds": None,
                   "provider_inference_seconds": None, "cache_hit_tokens": None,
                   "cost_basis": "recorded tokens; historical uniform-rate scenario; not invoice"}
            if condition == "baseline_rsa_long_context":
                completions = raw["completions"]
                row["aggregation_logical_calls"] = len(completions)
                row["aggregation_physical_attempts"] = total(c.get("physical_attempts") for c in completions)
                for field in ("prompt_tokens", "completion_tokens"):
                    row[field] = total(c.get(field) for c in completions)
                row["total_tokens"] = total([row["prompt_tokens"], row["completion_tokens"]])
                row["total_physical_attempts"] = row["aggregation_physical_attempts"]
                row["estimated_usd"] = (row["prompt_tokens"] * input_rate + row["completion_tokens"] * output_rate) / 1e6
            elif condition == "combined":
                for counter, target in (("logical_calls_including_failed", "aggregation_logical_calls"),
                                        ("physical_attempts", "aggregation_physical_attempts"),
                                        ("reported_prompt_tokens", "proxy_prompt_tokens"),
                                        ("reported_completion_tokens", "proxy_completion_tokens")):
                    value = raw["proxy_" + counter]
                    delta = value - previous.get(counter, 0)
                    if delta < 0:
                        raise ValueError("Proxy cumulative counter decreased")
                    row[target] = delta
                    previous[counter] = value
            if row["aggregation_physical_attempts"] is not None:
                row["aggregation_retry_attempts"] = row["aggregation_physical_attempts"] - row["aggregation_logical_calls"]
                if row["aggregation_retry_attempts"] < 0:
                    raise ValueError("Physical attempts below logical calls")
            row["logical_upstream_calls"] = row["root_logical_calls"] + row["direct_verifier_calls"] + row["aggregation_logical_calls"]
            row["minimum_observed_physical_attempts"] = (row["root_logical_calls"] + row["direct_verifier_calls"]
                + (row["aggregation_physical_attempts"] if row["aggregation_physical_attempts"] is not None else row["aggregation_logical_calls"]))
            tidy.append(row)
    efficiency = build_efficiency_report(runs, tidy, input_usd_per_million=input_rate, output_usd_per_million=output_rate)
    methods = []
    for condition in CONDITIONS:
        value = dict(efficiency["methods"][condition])
        rows = [r for r in tidy if r["condition"] == condition]
        value.update(condition=condition, token_f1=comparison["summary"][condition]["token_f1"],
                     execution_failures=comparison["summary"][condition]["failures"],
                     root_logical_calls=sum(r["root_logical_calls"] for r in rows),
                     direct_verifier_calls=sum(r["direct_verifier_calls"] for r in rows),
                     aggregation_logical_calls=sum(r["aggregation_logical_calls"] for r in rows),
                     aggregation_physical_attempts=total(r["aggregation_physical_attempts"] for r in rows),
                     aggregation_retry_attempts=total(r["aggregation_retry_attempts"] for r in rows),
                     total_physical_attempts=total(r["total_physical_attempts"] for r in rows),
                     minimum_observed_physical_attempts=sum(r["minimum_observed_physical_attempts"] for r in rows),
                     root_retry_attempts=None, direct_retry_attempts=None,
                     estimated_input_usd=value["recorded_prompt_tokens"] * input_rate / 1e6,
                     estimated_output_usd=value["recorded_completion_tokens"] * output_rate / 1e6,
                     logical_calls_per_correct=value["recorded_logical_upstream_calls"] / value["correct"])
        if sum(r["logical_upstream_calls"] for r in rows) != value["recorded_logical_upstream_calls"]:
            raise ValueError("Item and method logical call totals differ")
        if condition == "baseline_rsa_long_context":
            if sum(r["total_tokens"] for r in rows) != value["recorded_total_tokens"]:
                raise ValueError("RSA item and method tokens differ")
        if condition == "combined":
            models = runs[2]["summary"]["tokens"]["model_usage_summaries"]
            proxy = next(v for k, v in models.items() if "via-aggregator" in k)
            if (sum(r["proxy_prompt_tokens"] for r in rows) != proxy["total_input_tokens"]
                    or sum(r["proxy_completion_tokens"] for r in rows) != proxy["total_output_tokens"]):
                raise ValueError("Proxy usage mismatch or double counting")
        # Retained lower bounds must not masquerade as complete physical totals.
        value["observed_attempts_per_correct_lower_bound"] = value["upstream_attempts_per_correct"]
        value["recorded_upstream_attempts"] = value["total_physical_attempts"]
        value["upstream_attempts_per_correct"] = (
            value["total_physical_attempts"] / value["correct"]
            if value["total_physical_attempts"] is not None else None)
        methods.append(value)
    if [m["correct"] for m in methods] != [9, 9, 11]:
        raise ValueError("Historical primary score changed")
    for delta in efficiency["paired_combined_deltas"].values():
        for key in list(delta):
            if key.startswith("recorded_upstream_attempts_"):
                delta[key] = None
        delta["attempt_comparison_coverage"] = "Complete Combined physical attempts are unknown; attempt differences and ratios are unavailable."
    report = {"title": "Compact evaluation: expanded offline resource report", "model_calls_made_by_this_analysis": 0,
              "historical_inference_date": "2026-11-14", "analysis_date": "2026-11-21",
              "dataset_sha256": sha(dataset_path), "num_examples": 12,
              "primary_scoring": "qa-alias-exact-f1-v1", "methods": methods,
              "combined_vs_baselines": comparison["combined_vs_baselines"],
              "incremental_resources": efficiency["paired_combined_deltas"],
              "pricing": {**pricing, "interpretation": "Historical rates reused from saved 17 November report; not a current price assertion or provider bill."},
              "settings": {run["condition"]: run["run_config"] for run in runs},
              "coverage": {"full_run_tokens": "recorded successful client/provider usage; failed attempt usage may be absent",
                  "logical_calls": "complete successful calls in these retained runs, including upstream aggregation",
                  "physical_attempts": "RSA measured; RLM and Combined full totals unavailable; lower bounds reported separately",
                  "retries": "RSA all retained aggregation retries; Combined proxy retries only; historical direct retries unknown",
                  "per_item_tokens": "RSA measured; RLM and Combined full per-item totals unavailable; Combined proxy portion retained",
                  "cost": "estimated from retained input/output tokens at explicit historical rates; not invoice",
                  "latency": "item wall time including client pacing and retries; queue/inference decomposition unavailable",
                  "cache": "cache-hit/cache-miss tokens not retained"},
              "source_sha256": before, "report_script_sha256": sha(Path(__file__))}
    return report, tidy, runs, source_paths


def figures(report, rows, runs):
    m = report["methods"]
    fig, ax = plt.subplots(2, 2, figsize=(12, 8))
    bars(ax[0, 0], [r["strict_exact_match"] * 100 for r in m], "Strict exact match (%)", "{:.1f}%")
    bars(ax[0, 1], [r["token_f1"] * 100 for r in m], "Mean token F1 (%)", "{:.1f}%")
    ax[0, 0].set_ylim(0, 108)
    ax[0, 1].set_ylim(0, 108)
    bars(ax[1, 0], [r["recorded_logical_upstream_calls"] for r in m], "Successful upstream LLM calls")
    bars(ax[1, 1], [r["estimated_recorded_usd"] for r in m], "Estimated recorded usage (USD)", "${:.5f}")
    save(fig, "01_quality_and_resources.png", "Compact QA: answer quality and computational cost\n12 evaluation questions per method", "Recorded 14 November 2026 results. Cost scenario: USD 0.15 per million input tokens; USD 0.60 per million output tokens.")

    fig, ax = plt.subplots(figsize=(10, 5.5))
    prompt, completion = [r["recorded_prompt_tokens"] for r in m], [r["recorded_completion_tokens"] for r in m]
    ax.bar(LABELS, prompt, color=COLORS, label="Input tokens")
    ax.bar(LABELS, completion, bottom=prompt, color=COLORS, alpha=.5, hatch="//", label="Output tokens")
    for i, r in enumerate(m):
        ax.text(i, r["recorded_total_tokens"] + 1000, f"{r['recorded_total_tokens']:,g}", ha="center")
    ax.set_ylabel("Recorded tokens, complete method total")
    ax.set_ylim(0, max(r["recorded_total_tokens"] for r in m) * 1.2)
    ax.legend()
    save(fig, "02_token_composition.png", "Input and output token usage", "Proxy tokens are included once. Missing failed-attempt usage is not estimated.")

    fig, ax = plt.subplots(figsize=(10, 5.5))
    bottom = np.zeros(3)
    for field, label, color in (("root_logical_calls", "RLM root", "#2878A5"),
                                ("direct_verifier_calls", "Direct verifier", "#49A997"),
                                ("aggregation_logical_calls", "Aggregation upstream", "#7954A2")):
        values = [r[field] for r in m]
        ax.bar(LABELS, values, bottom=bottom, label=label, color=color)
        bottom += values
    for i, value in enumerate(bottom):
        ax.text(i, value + 1, f"{int(value)} calls", ha="center")
    ax.set_ylim(0, 75)
    ax.set_ylabel("Successful logical model calls")
    ax.legend(loc="upper left")
    save(fig, "03_llm_call_breakdown.png", "Count upstream model work, including the aggregation proxy", "Combined: 12 root + 48 aggregation calls = 60. Its 12 proxy requests are not added again.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5))
    bars(axes[0], [r["minimum_observed_physical_attempts"] for r in m], "Observed attempt minimum; RSA complete")
    for i in (0, 2):
        axes[0].text(i, 1, "LOWER BOUND", ha="center", rotation=90, color="white", fontsize=9, va="bottom")
    values = [m[1]["aggregation_retry_attempts"], m[2]["aggregation_retry_attempts"]]
    axes[1].bar(["RSA aggregation", "Combined proxy only"], values, color=COLORS[1:])
    for i, value in enumerate(values):
        axes[1].text(i, value + .3, str(int(value)), ha="center")
    axes[1].set_ylim(0, max(values) * 1.3)
    axes[1].set_title("Measured aggregation retries")
    save(fig, "04_attempts_and_retries.png", "Physical attempts: measured portions and honest coverage", "RLM/direct root retries were not retained. Unknown complete totals are not reported as zero.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5))
    x = np.arange(3)
    for offset, (field, label) in enumerate((("mean_elapsed_seconds", "Mean"), ("p50_elapsed_seconds", "Median"), ("p95_elapsed_seconds", "p95"))):
        axes[0].bar(x + (offset - 1) * .24, [r[field] for r in m], .23, label=label)
    axes[0].set_xticks(x, LABELS)
    axes[0].set_ylabel("Seconds per item")
    axes[0].legend()
    for i, condition in enumerate(CONDITIONS):
        values = [r["elapsed_seconds"] for r in rows if r["condition"] == condition]
        axes[1].scatter(np.full(12, i) + np.linspace(-.12, .12, 12), values, color=COLORS[i], s=35)
    axes[1].set_xticks(x, LABELS)
    axes[1].set_ylabel("Every observed item latency (seconds)")
    save(fig, "05_latency_distribution.png", "Latency distribution across the same twelve questions", "Wall time includes pacing, retries and provider waits. Quantiles interpolate at (n-1)q.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5))
    ins = [r["estimated_input_usd"] for r in m]
    axes[0].bar(LABELS, ins, color=COLORS, label="Input")
    axes[0].bar(LABELS, [r["estimated_output_usd"] for r in m], bottom=ins, color=COLORS, alpha=.45, hatch="//", label="Output")
    axes[0].set_title("Estimated total USD")
    axes[0].legend()
    bars(axes[1], [r["estimated_usd_per_correct"] for r in m], "Estimated USD per correct answer", "${:.6f}")
    rate = report["pricing"]
    save(fig, "06_estimated_cost.png", "Estimated cost from recorded tokens", f"Historical scenario: input ${rate['input_usd_per_million']:g}/M and output ${rate['output_usd_per_million']:g}/M. No invoice or current-price claim.")

    fig, axes = plt.subplots(1, 3, figsize=(14, 5.5))
    for ax, field, title, fmt in ((axes[0], "tokens_per_correct", "Tokens per correct answer", "{:,.0f}"),
                                 (axes[1], "seconds_per_correct", "Seconds per correct answer", "{:.1f}"),
                                 (axes[2], "logical_calls_per_correct", "Logical calls per correct answer", "{:.2f}")):
        bars(ax, [r[field] for r in m], title, fmt)
    save(fig, "07_resources_per_correct.png", "Resource efficiency, retaining every question", "Totals divide by 9 RLM, 9 RSA or 11 Combined correct answers; unsuccessful answers still consume resources.")

    fig, ax = plt.subplots(figsize=(10, 5.5))
    base = np.zeros(2)
    comparisons = [report["combined_vs_baselines"][c] for c in CONDITIONS[:2]]
    for field, label, color in (("wins", "Combined wins", "#49A997"), ("losses", "Combined losses", "#C95C54"), ("ties", "Ties", "#CBD5E1")):
        values = [r[field] for r in comparisons]
        ax.barh(["Compared with RLM", "Compared with RSA"], values, left=base, label=label, color=color)
        for i, value in enumerate(values):
            if value:
                ax.text(base[i] + value / 2, i, str(value), ha="center", va="center")
        base += values
    ax.set_xlim(0, 12)
    ax.set_xlabel("Matched questions")
    ax.legend(loc="lower center", bbox_to_anchor=(.5, -.30), ncol=3)
    save(fig, "08_paired_outcomes.png", "Combined gained two answers and lost none in this saved run", "Two-sided paired exact p=0.5 against each baseline. Twelve questions do not establish general superiority.")

    fig, ax = plt.subplots(figsize=(12, 4.8))
    matrix = np.array([[int(r["strict_correct"]) for r in rows if r["condition"] == c] for c in CONDITIONS])
    ax.imshow(matrix, cmap=matplotlib.colors.ListedColormap(["#F2C1BC", "#A5D8C4"]), vmin=0, vmax=1, aspect="auto")
    for i in range(3):
        for j in range(12):
            ax.text(j, i, "Correct" if matrix[i, j] else "Miss", ha="center", va="center", fontsize=8)
    ax.set_yticks(range(3), LABELS)
    ax.set_xticks(range(12), [str(i + 1) for i in range(12)])
    ax.set_xlabel("Original compact evaluation item")
    save(fig, "09_item_correctness.png", "Every original answer outcome", "Original references, predictions, aliases, primary scoring and denominator are unchanged.")

    fig, ax = plt.subplots(figsize=(12, 5.5))
    for condition, label, color in zip(CONDITIONS, LABELS, COLORS):
        ax.plot(range(1, 13), [r["elapsed_seconds"] for r in rows if r["condition"] == condition], marker="o", label=label, color=color)
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("Original compact evaluation item")
    ax.set_ylabel("Item wall time (seconds)")
    ax.legend()
    save(fig, "10_item_latency.png", "Per-question latency on identical tasks", "Connecting lines follow item order; they do not represent time trends or independent repetitions.")

    fig, axes = plt.subplots(1, 3, figsize=(14, 5.5))
    for ax, field, title in ((axes[0], "recorded_total_tokens", "Recorded tokens"),
                             (axes[1], "recorded_logical_upstream_calls", "Successful LLM calls"),
                             (axes[2], "estimated_recorded_usd", "Estimated USD")):
        for i, r in enumerate(m):
            ax.scatter(r[field], r["strict_exact_match"], color=COLORS[i], s=95)
            ax.annotate(LABELS[i], (r[field], r["strict_exact_match"]), xytext=(0, 10 + (i == 1) * 10), textcoords="offset points", ha="center")
        ax.set_xlabel(title)
        ax.set_ylim(.65, 1.04)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.margins(x=.25)
    axes[0].set_ylabel("Strict exact match")
    save(fig, "11_quality_resource_tradeoff.png", "The observed accuracy gain used additional resources", "Descriptive tradeoffs for this saved run. Extra work and higher accuracy do not establish a causal benefit.")


def saved_multibench_figure(report, sources):
    cohorts = []
    exported = []
    families = ("single_needle", "multi_needle", "variable_tracking", "aggregation", "real_qa")
    family_labels = ("Single-needle\nretrieval", "Multi-needle\nretrieval", "Variable\ntracking", "Filtered\naggregation", "Natural-text\nQA")
    for run_id, date in (("matched_v1", "15 November 2026"), ("single_eval_2026-11-17", "17 November 2026")):
        summary_path = ROOT / "results/graphs/multibench_eval" / run_id / "summary.json"
        manifest_path = ROOT / "results/metrics/multibench_eval" / run_id / "run_manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        data = json.loads(summary_path.read_bytes())
        if manifest["status"] != "complete" or manifest["dataset_sha256"] != data["shared_config"]["benchmark_sha256"]:
            raise ValueError("Saved multibench provenance mismatch")
        raw_paths = [Path(manifest["runs"][condition]) for condition in CONDITIONS]
        raw_runs = [json.loads(path.read_bytes()) for path in raw_paths]
        verified = compare_runs(raw_runs)
        for condition in CONDITIONS:
            if verified["summary"][condition]["correct_strict"] != data["methods"][condition]["correct"]:
                raise ValueError("Saved multibench score mismatch")
            if sum(data["by_family"][family][condition]["correct"] for family in families) != data["methods"][condition]["correct"]:
                raise ValueError("Family scores do not sum to complete evaluation")
            for family in families:
                value = data["by_family"][family][condition]
                exported.append({"run_id": run_id, "date": date, "family": family, "condition": condition,
                                 "correct": value["correct"], "num_examples": value["num_examples"],
                                 "strict_exact_match": value["strict_exact_match"], "status": "recorded"})
        for path in (summary_path, manifest_path, *raw_paths):
            report["source_sha256"][str(path.relative_to(ROOT))] = sha(path)
            sources.append(path)
        cohorts.append({"run_id": run_id, "date": date, "methods": data["methods"], "by_family": data["by_family"],
                        "dataset_sha256": manifest["dataset_sha256"]})
    if cohorts[0]["dataset_sha256"] != cohorts[1]["dataset_sha256"]:
        raise ValueError("These run panels must refer to the same frozen questions")
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.5))
    x = np.arange(len(families))
    for ax, cohort in zip(axes, cohorts):
        totals = " | ".join(f"{label} {cohort['methods'][condition]['correct']}/30" for condition, label in zip(CONDITIONS, LABELS))
        ax.set_title(cohort["date"] + "\n" + totals, fontsize=11)
        for i, (condition, label, color) in enumerate(zip(CONDITIONS, LABELS, COLORS)):
            values = [cohort["by_family"][f][condition]["strict_exact_match"] for f in families]
            pos = x + (i - 1) * .25
            ax.bar(pos, values, width=.24, color=color, label=label)
            for at, family, value in zip(pos, families, values):
                ax.text(at, value + .015, f"{cohort['by_family'][family][condition]['correct']}/6", ha="center", fontsize=8)
        ax.set_xticks(x, family_labels, fontsize=9)
        ax.set_ylim(0, 1.12)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_ylabel("Strict exact-match accuracy")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(.5, .86), ncol=3, frameon=False)
    save(fig, "13_recorded_multibench_accuracy.png", "Five-family benchmark: strict exact-match accuracy\nTwo recorded evaluations on the same 30 questions", "Six questions per family. The two panels reuse the same frozen items; they are not independent datasets or a pooled sample.")
    report["saved_multibench"] = cohorts
    csv_file("multibench_family_results.csv", exported)


def write_report(report, rows):
    report["figures"] = FIGURES
    write_json(OUT / "summary.json", report)
    csv_file("method_summary.csv", report["methods"])
    csv_file("per_item.csv", rows)
    params = [{"condition": condition, "parameter": key, "recorded_value": value}
              for condition, settings in report["settings"].items() for key, value in settings.items()]
    csv_file("recorded_parameters.csv", params)
    lines = ["# Compact evaluation: expanded offline resource report", "",
             "**No new model calls.** This report reuses the original 14 November 2026 compact evaluation: "
             "12 fixed questions and the same saved predictions, aliases and primary scorer. "
             "It adds measurements and figures; it is not a new inference run or a result for today's updated aggregator.", "",
             "| Method | Exact match | F1 | Mean seconds | Logical LLM calls | Recorded tokens | Estimated USD | USD / correct |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for label, r in zip(LABELS, report["methods"]):
        lines.append(f"| {label} | {r['correct']}/12 ({r['strict_exact_match']:.1%}) | {r['token_f1']:.2%} | "
                     f"{r['mean_elapsed_seconds']:.2f} | {r['recorded_logical_upstream_calls']:g} | {r['recorded_total_tokens']:,.0f} | "
                     f"${r['estimated_recorded_usd']:.6f} | ${r['estimated_usd_per_correct']:.6f} |")
    lines += ["", "Combined gained two exact matches and lost none against each baseline. The two-sided paired exact p-value "
              "is 0.5 against each. This small saved run supports the observed difference, not general or statistically significant superiority.", "",
              "## Accounting and missing telemetry", "",
              "Successful logical calls are **24 RLM, 48 RSA and 60 Combined**. Combined's 12 proxy requests expand to 48 upstream "
              "aggregation calls; they are not added as a further 12 calls. Its proxy tokens are already present in the saved client usage "
              "and are included exactly once.", "",
              "| Method | Successful logical calls | Measured aggregation attempts | Measured aggregation retries | Minimum observed total attempts | Complete physical attempt total |",
              "|---|---:|---:|---:|---:|---|"]
    for label, r in zip(LABELS, report["methods"]):
        fmt = lambda value: "unknown" if value is None else f"{value:g}"
        lines.append(f"| {label} | {fmt(r['recorded_logical_upstream_calls'])} | {fmt(r['aggregation_physical_attempts'])} | "
                     f"{fmt(r['aggregation_retry_attempts'])} | {fmt(r['minimum_observed_physical_attempts'])} | {fmt(r['total_physical_attempts'])} |")
    lines += ["", "RLM/direct-root retries and token usage from some unsuccessful attempts were not retained. "
              "Unknown values are blank in CSV and null in JSON, never invented or treated as zero. "
              "RSA per-item tokens are available; RLM and Combined complete per-item token totals are not. "
              "Combined per-item proxy token deltas are exported separately. Item-level logical root calls are recovered only after "
              "matching each saved root trajectory to its question. No item token allocation is guessed from method averages.", "",
              "Queue versus inference time, cache-hit tokens, and actual billed charges were not recorded. Wall time includes pacing and retries.", "",
              "## Estimated cost", "",
              f"The explicit historical uniform-rate scenario is **${report['pricing']['input_usd_per_million']:g} per million input tokens** and "
              f"**${report['pricing']['output_usd_per_million']:g} per million output tokens**, reused from the saved 17 November report. "
              "Formula: `(recorded input tokens × input rate + recorded output tokens × output rate) / 1,000,000`. "
              "These estimates are not current provider prices or invoices. Missing failed-attempt usage, caching and free-tier treatment are not reconstructed.", "",
              "## Recorded experiment parameters", "",
              "`recorded_parameters.csv` and `summary.json` retain all public settings found in the historical run files: "
              "model/provider, reasoning effort, completion/input limits, temperatures, population, rounds, seed, consensus guard, "
              "RLM depth/iterations/concurrency, evidence policy and configured fallback labels. "
              "The original RLM iteration limit was **4**. Newer settings are not backfilled into historical runs. "
              "Missing maximum-request-token bounds, direct-inference schema and other later additions remain unrecorded.", "",
              "## Saved five-family benchmark results", "",
              "The added multibench figure uses actual completed runs, with no projected accuracy. On 15 November Combined scored "
              "29/30, RLM 28/30 and RSA 26/30. On 17 November Combined scored 28/30, RLM 29/30 and RSA 27/30 on the same questions. "
              "Combined leads both baselines in the first run, while the later run changes that ranking. These records do not establish "
              "a consistent or statistically clear Combined advantage. Both complete runs are shown to retain that distinction.", "",
              "[Recorded family scores](multibench_family_results.csv)", "",
              "## Files and reproduction", "",
              "- [Method totals](method_summary.csv)", "- [All 36 saved method/item outcomes and available measurements](per_item.csv)",
              "- [Historical settings](recorded_parameters.csv)", "- [Machine-readable report and source hashes](summary.json)",
              "- [Integrity checks](validation.json)", "- [Open visual gallery](index.html)", "",
              "Rebuild locally without model requests:", "", "```powershell",
              'python "final graphs/build_report.py"', "```", "",
              "All source inputs are hashed before and after analysis. The original dataset, metrics, manifest, predictions, "
              "primary scores and existing graphs are unchanged. The report script is stored alongside the exports.", "", "## Figures", ""]
    for item in FIGURES:
        lines += [f"### {item['title']}", "", item["caption"], "", f"![{item['title']}]({item['file']})", ""]
    (OUT / "report.md").write_text("\n".join(lines), encoding="utf-8")
    cards = "\n".join(f"<section><h2>{html.escape(f['title'])}</h2><p>{html.escape(f['caption'])}</p>"
                       f"<a href='{f['file']}'><img src='{f['file']}' alt='{html.escape(f['title'])}' loading='lazy'></a></section>" for f in FIGURES)
    table = "".join(f"<tr><td>{label}</td><td>{r['correct']}/12</td><td>{r['token_f1']:.2%}</td><td>{r['recorded_logical_upstream_calls']:g}</td>"
                    f"<td>{r['recorded_total_tokens']:,.0f}</td><td>${r['estimated_recorded_usd']:.6f}</td></tr>" for label, r in zip(LABELS, report['methods']))
    page = ("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Compact evaluation — expanded resource report</title><style>body{font:16px system-ui;background:#f1f5f9;color:#172033;max-width:1180px;margin:auto;padding:28px}"
            "section,header{background:white;border-radius:12px;padding:24px;margin-bottom:24px}img{width:100%;height:auto}table{border-collapse:collapse;width:100%}"
            "td,th{text-align:left;padding:12px;border-bottom:1px solid #ddd}p{line-height:1.6}a{color:#286b98}.note{background:#fff4d6;padding:16px;border-radius:8px}</style>"
            "<header><h1>Compact evaluation: expanded resources</h1><p>Original 14 November result. 12 fixed questions. <strong>Zero new model calls.</strong></p>"
            "<table><tr><th>Method</th><th>Exact</th><th>F1</th><th>LLM calls</th><th>Recorded tokens</th><th>Estimated USD</th></tr>" + table + "</table>"
            "<p class='note'>Costs use the saved historical scenario: $0.15/M input and $0.60/M output. They are not invoices or a current price claim. "
            "Root retries and some historical usage are unknown. Combined's observed advantage is 2/12 questions; paired p=0.5 against each baseline.</p>"
            "<p><a href='report.md'>Full report</a> · <a href='method_summary.csv'>Method CSV</a> · <a href='per_item.csv'>Item CSV</a> · "
            "<a href='recorded_parameters.csv'>Settings CSV</a> · <a href='summary.json'>JSON</a> · <a href='validation.json'>Integrity</a></p></header>" + cards + "</html>")
    (OUT / "index.html").write_text(page, encoding="utf-8")


def main():
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False})
    report, rows, runs, sources = build()
    figures(report, rows, runs)
    saved_multibench_figure(report, sources)
    write_report(report, rows)
    unchanged = all(sha(path) == report["source_sha256"][str(path.relative_to(ROOT))] for path in sources)
    if not unchanged:
        raise ValueError("An analysis input changed during export")
    validation = {"status": "passed", "model_calls_made": 0, "network_calls_made": 0,
                  "dataset_items": 12, "exported_method_item_rows": len(rows), "png_figures": len(FIGURES),
                  "original_scores_preserved": [m["correct"] for m in report["methods"]] == [9, 9, 11],
                  "original_scorer_sha256_matches": True, "all_source_inputs_unchanged": unchanged,
                  "method_and_item_call_totals_match": True, "proxy_tokens_counted_once": True,
                  "missing_full_attempt_totals_preserved": [m["total_physical_attempts"] for m in report["methods"]],
                  "source_sha256": report["source_sha256"]}
    write_json(OUT / "validation.json", validation)
    print(json.dumps({"output": str(OUT), "model_calls": 0, "figures": len(FIGURES),
                      "correct": [m["correct"] for m in report["methods"]],
                      "tokens": [m["recorded_total_tokens"] for m in report["methods"]],
                      "estimated_usd": [m["estimated_recorded_usd"] for m in report["methods"]]}, indent=2))


if __name__ == "__main__":
    main()
