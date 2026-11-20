"""One offline analysis of a matched run: quality, time, tokens, calls and cost.

Uses explicit token prices. Does not invoke any model or rerun any question.
"""

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from experiments import analyze_multibench as quality
from src.efficiency import _number, _quantile, _usage

CONDITIONS = quality.CONDITIONS
LABELS = quality.LABELS
COLORS = quality.COLORS
NOTE = (
    "One stochastic evaluation per method; all items and failures retained. "
    "Time is item wall time including client pacing, provider waits and retries. "
    "Direct-client telemetry, where available, retains failed-attempt usage independently of RLM success. "
    "Combined replaces proxy requests with upstream aggregation calls and counts proxy tokens once. "
    "Historical direct retry counts can be incomplete. Unknown measurements remain null. "
    "USD is a uniform uncached token-rate estimate, not an invoice or measured account charge; "
    "free-tier allowances, caching discounts and usage absent from provider error responses are not priced. "
    "Family, depth, length and difficulty comparisons are descriptive; this single run measures no between-run variance."
)


def _total(values):
    values = list(values)
    return sum(values) if values and all(_number(v) is not None for v in values) else None


def resource_rows(runs, scored_rows, input_rate, output_rate):
    """Recover per-item resources without double-counting cumulative proxy data."""
    if _number(input_rate) is None or _number(output_rate) is None:
        raise ValueError("Both USD rates must be finite, nonnegative numbers.")
    scored = {(row["condition"], row["id"]): row for row in scored_rows}
    result = []
    for run in runs:
        condition = run["condition"]
        previous = {}
        for raw in run["examples"]:
            row = dict(scored[(condition, raw["id"])])
            usage = _usage(raw.get("usage"))
            direct = raw.get("direct_inference")
            measured = isinstance(direct, dict) and direct.get("schema_version") == "direct-inference-v1"
            prompt, completion = usage["prompt"], usage["completion"]
            direct_calls = direct.get("logical_calls") if measured else usage["direct"]
            direct_attempts = direct.get("physical_attempts") if measured else direct_calls
            aggregation_calls = aggregation_attempts = 0
            proxy_seconds = None
            coverage = "direct physical attempts measured" if measured else "direct retries unavailable; attempts are a lower bound"
            if measured:
                prompt, completion = direct.get("prompt_tokens"), direct.get("completion_tokens")
            if condition == "baseline_rsa_long_context":
                completions = raw.get("completions")
                direct_calls = direct_attempts = 0
                aggregation_calls = len(completions) if isinstance(completions, list) else None
                aggregation_attempts = _total(c.get("physical_attempts") for c in completions) if completions else None
                coverage = "aggregation physical attempts measured" if aggregation_attempts is not None else "aggregation telemetry missing"
            elif condition == "combined":
                def delta(key):
                    value = _number(raw.get("proxy_" + key))
                    before = previous.get(key, 0)
                    previous[key] = value
                    if value is None or before is None:
                        return None
                    if value < before:
                        raise ValueError(f"Cumulative proxy counter decreased: {key}")
                    return value - before

                aggregation_calls = delta("logical_calls_including_failed")
                aggregation_attempts = delta("physical_attempts")
                proxy_prompt = delta("reported_prompt_tokens")
                proxy_completion = delta("reported_completion_tokens")
                proxy_seconds = delta("elapsed_seconds")
                if measured:
                    prompt = _total([prompt, proxy_prompt])
                    completion = _total([completion, proxy_completion])
                # Without direct telemetry, RLM usage already includes proxy tokens.
                # Never add proxy token deltas to that historical client total.
            logical = _total([direct_calls, aggregation_calls])
            attempts = _total([direct_attempts, aggregation_attempts])
            retries = (max(0, attempts - logical)
                       if attempts is not None and logical is not None
                       and (measured or condition == "baseline_rsa_long_context") else None)
            tokens = _total([prompt, completion])
            input_cost = prompt * input_rate / 1e6 if prompt is not None else None
            output_cost = completion * output_rate / 1e6 if completion is not None else None
            row.update(prompt_tokens=prompt, completion_tokens=completion, total_tokens=tokens,
                       recorded_prompt_tokens=prompt, recorded_completion_tokens=completion,
                       direct_logical_calls=direct_calls, aggregation_logical_calls=aggregation_calls,
                       logical_upstream_calls=logical, upstream_attempts=attempts, retry_attempts=retries,
                       input_cost_usd=input_cost, output_cost_usd=output_cost,
                       estimated_usd=_total([input_cost, output_cost]),
                       proxy_elapsed_seconds=proxy_seconds, accounting_coverage=coverage,
                       verification_attempts=raw.get("verification_attempts"),
                       evidence_characters=raw.get("evidence_characters"))
            result.append(row)
    return result


def summarize(rows):
    count = len(rows)
    correct = sum(row["strict_correct"] for row in rows)
    times = [row["elapsed_seconds"] for row in rows]
    output = dict(num_examples=count, correct=correct, exact_match=correct/count,
                  token_f1=mean(row["token_f1"] for row in rows),
                  execution_failures=sum(row["execution_failed"] for row in rows),
                  total_seconds=sum(times), mean_seconds=mean(times),
                  p50_seconds=_quantile(times, .5), p95_seconds=_quantile(times, .95),
                  min_seconds=min(times), max_seconds=max(times))
    for field in ("prompt_tokens", "completion_tokens", "total_tokens", "direct_logical_calls",
                  "aggregation_logical_calls", "logical_upstream_calls", "upstream_attempts",
                  "retry_attempts", "input_cost_usd", "output_cost_usd", "estimated_usd"):
        value = _total(row[field] for row in rows)
        output[field] = value
        output["mean_" + field] = value / count if value is not None else None
        if field in ("total_tokens", "upstream_attempts", "estimated_usd"):
            output[field + "_per_correct"] = value / correct if value is not None and correct else None
    output["seconds_per_correct"] = sum(times)/correct if correct else None
    return output


def grouped_rows(rows, dimension):
    groups = defaultdict(list)
    for row in rows:
        groups[(row[dimension], row["condition"])].append(row)
    return [{dimension: value, "condition": condition, **summarize(selected)}
            for (value, condition), selected in groups.items()]


def create_figures(report, rows, output_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import PercentFormatter

    methods = report["resources"]["methods"]
    families = report["families"]
    labels = [LABELS[c] for c in CONDITIONS]
    files = []
    family_data = {(r["dataset_family"], r["condition"]): r for r in report["resources"]["by_family"]}
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titleweight": "bold", "figure.facecolor": "white"})

    def save(fig, stem, note):
        fig.text(.015, .015, note, fontsize=8, color="#475569", va="bottom")
        fig.tight_layout(rect=(0, .08, 1, .96))
        name = stem + ".png"
        fig.savefig(output_dir / name, dpi=240, bbox_inches="tight")
        plt.close(fig)
        files.append(name)

    def bars(ax, field, title, scale=1):
        values = [methods[c][field] for c in CONDITIONS]
        for i, value in enumerate(values):
            if value is None:
                ax.text(i, .04, "Unknown", transform=ax.get_xaxis_transform(), ha="center", fontsize=8)
            else:
                bar = ax.bar(i, value*scale, color=COLORS[i], width=.65)
                ax.bar_label(bar, labels=[f"{value*scale:,.3g}"], padding=4, fontsize=9)
        ax.set_xticks(range(3), labels)
        ax.set_title(title)
        ax.set_ylim(bottom=0)
        ax.margins(y=.22)
        ax.grid(axis="y", alpha=.18)
        ax.set_axisbelow(True)

    fig, axes = plt.subplots(2, 3, figsize=(15, 9))
    for ax, (field, title, scale) in zip(axes.flat, (
        ("exact_match", "Strict exact match (%)", 100),
        ("token_f1", "Mean token F1 (%)", 100),
        ("total_seconds", "Sum of item wall times (seconds)", 1),
        ("estimated_usd", "Estimated uncached token cost (USD)", 1),
        ("upstream_attempts", "Physical upstream LLM attempts", 1),
        ("total_tokens", "Provider-reported tokens", 1))):
        bars(ax, field, title, scale)
    fig.suptitle(f"One evaluation | {report['num_examples']} matched items | five benchmark families", fontsize=16)
    save(fig, "09_complete_dashboard", "Token-rate USD estimate, not a bill. Wall times include pacing and retries. Physical attempts include measured retries.")

    fig, axes = plt.subplots(2, 3, figsize=(17, 10))
    for ax, (field, title, scale) in zip(axes.flat, (
        ("exact_match", "Exact match (%)", 100), ("mean_seconds", "Mean seconds / item", 1),
        ("mean_estimated_usd", "Estimated USD / item", 1),
        ("mean_upstream_attempts", "Physical LLM attempts / item", 1),
        ("mean_total_tokens", "Tokens / item", 1), ("token_f1", "Mean token F1 (%)", 100))):
        for i, c in enumerate(CONDITIONS):
            values = [family_data[(f, c)][field] for f in families]
            x = np.arange(len(families))+(i-1)*.25
            values = [v*scale if v is not None else np.nan for v in values]
            ax.bar(x, values, width=.24, color=COLORS[i], label=LABELS[c])
        ax.set_xticks(range(len(families)), [quality.FAMILY_LABELS.get(f, f).replace(" ", "\n") for f in families], fontsize=8)
        ax.set_title(title)
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=.2)
        ax.set_axisbelow(True)
    fig.legend(*axes.flat[0].get_legend_handles_labels(), loc="upper center", ncol=3,
               bbox_to_anchor=(.5, .995), fontsize=9, frameon=False)
    save(fig, "10_all_metrics_by_benchmark", "Matched questions in each family. These are compact adaptations, not official long-context benchmark scores.")

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    for i, c in enumerate(CONDITIONS):
        times = sorted(r["elapsed_seconds"] for r in rows if r["condition"] == c)
        axes[0].boxplot([times], positions=[i], widths=.55, patch_artist=True,
                        boxprops={"facecolor":COLORS[i], "alpha":.35}, medianprops={"color":"#0f172a"})
        axes[0].scatter([i+(j%5-2)*.04 for j in range(len(times))], times, s=12, color=COLORS[i], alpha=.65)
        axes[1].step(times, np.arange(1,len(times)+1)/len(times), where="post", color=COLORS[i], label=LABELS[c])
    axes[0].set_xticks(range(3), labels)
    axes[0].set_ylabel("Item wall time (seconds)")
    axes[0].set_title("Latency distribution and every item")
    axes[1].set_title("Empirical latency CDF")
    axes[1].set_xlabel("Seconds / item")
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1].legend(fontsize=8)
    for j, (field, label) in enumerate((("mean_seconds", "Mean"), ("p50_seconds", "p50"), ("p95_seconds", "p95"))):
        axes[2].bar(np.arange(3)+(j-1)*.25, [methods[c][field] for c in CONDITIONS], width=.24, label=label)
    axes[2].set_xticks(range(3), labels)
    axes[2].set_title("Mean, median and p95 (seconds)")
    axes[2].legend(fontsize=8)
    save(fig, "11_latency_distribution", "Quantiles use linear interpolation at (n-1)q. Distributions are across questions, not repeated runs.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for ax, components, title in (
        (axes[0], (("prompt_tokens", "Input tokens"), ("completion_tokens", "Output tokens")), "Token composition"),
        (axes[1], (("input_cost_usd", "Input cost"), ("output_cost_usd", "Output cost")), "Estimated uncached cost (USD)")):
        bottom = np.zeros(3)
        for (field, label), color in zip(components, ("#2878A5", "#D48A25")):
            values = np.array([methods[c][field] if methods[c][field] is not None else np.nan for c in CONDITIONS])
            ax.bar(range(3), values, bottom=bottom, color=color, label=label)
            bottom += values
        ax.set_xticks(range(3), labels)
        ax.set_title(title)
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=.18)
        ax.set_axisbelow(True)
    pricing = report["resources"]["pricing"]
    save(fig, "12_token_and_cost_composition", f"USD / million tokens: input {pricing['input_usd_per_million']:g}; output {pricing['output_usd_per_million']:g}. No free-tier or cache discount applied.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    bottom = np.zeros(3)
    for field, label, color in (("direct_logical_calls", "Direct logical calls", "#2878A5"),
                                ("aggregation_logical_calls", "Aggregation logical calls", "#7954A2"),
                                ("retry_attempts", "Additional retry attempts", "#D48A25")):
        values = np.array([methods[c][field] if methods[c][field] is not None else np.nan for c in CONDITIONS])
        axes[0].bar(range(3), values, bottom=bottom, label=label, color=color)
        bottom += values
    axes[0].set_xticks(range(3), labels)
    axes[0].set_title("LLM work: logical calls and retries")
    axes[0].legend(fontsize=8)
    bars(axes[1], "mean_upstream_attempts", "Physical upstream attempts / item")
    save(fig, "13_llm_invocations_and_retries", "A proxy HTTP request is expanded into its upstream candidate/synthesis calls. Historical retry components may be unknown.")

    fig, axes = plt.subplots(1, 4, figsize=(18, 5))
    for ax, field, title in zip(axes, ("mean_seconds", "mean_estimated_usd", "mean_upstream_attempts", "mean_total_tokens"),
                               ("Mean wall seconds / item", "Estimated USD / item", "LLM attempts / item", "Tokens / item")):
        for i, c in enumerate(CONDITIONS):
            x = methods[c][field]
            if x is not None:
                ax.scatter(x, methods[c]["exact_match"], s=110, color=COLORS[i], marker=("o","s","D")[i])
                ax.annotate(LABELS[c], (x, methods[c]["exact_match"]), xytext=(0, 9+12*(i%2)), textcoords="offset points", ha="center", fontsize=8)
        ax.set_xlabel(title)
        ax.set_ylabel("Strict exact match")
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set_xlim(left=0)
        ax.set_ylim(0,1.2)
        ax.margins(x=.25)
        ax.grid(alpha=.18)
    save(fig, "14_quality_resource_frontiers", "Upper-left favors higher accuracy with fewer resources. Points are one run; no causal or general efficiency claim follows.")

    fig, axes = plt.subplots(1, 4, figsize=(17, 5))
    for ax, field, title in zip(axes, ("seconds_per_correct", "estimated_usd_per_correct", "upstream_attempts_per_correct", "total_tokens_per_correct"),
                               ("Seconds / correct answer", "Estimated USD / correct", "LLM attempts / correct", "Tokens / correct answer")):
        bars(ax, field, title)
    save(fig, "15_resources_per_correct_answer", "All resources, including resources spent on wrong answers, divided by exact matches. Undefined when a method has no correct answer.")

    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    for ax, family in zip(axes.flat, families):
        for i, c in enumerate(CONDITIONS):
            items = [r for r in rows if r["condition"] == c and r["dataset_family"] == family]
            for r in items:
                if r["estimated_usd"] is not None and r["upstream_attempts"] is not None:
                    ax.scatter(r["elapsed_seconds"], r["estimated_usd"], s=25+20*r["upstream_attempts"],
                               facecolors=COLORS[i] if r["strict_correct"] else "none", edgecolors=COLORS[i], alpha=.7)
            ax.scatter([], [], color=COLORS[i], label=LABELS[c])
        ax.set_title(quality.FAMILY_LABELS.get(family, family))
        ax.set_xlabel("Item wall seconds")
        ax.set_ylabel("Estimated USD")
        ax.legend(fontsize=7)
        ax.grid(alpha=.16)
    for ax in list(axes.flat)[len(families):]:
        ax.set_visible(False)
    save(fig, "16_benchmark_time_cost_calls", "Every question: filled = correct, hollow = incorrect; marker area grows with upstream LLM attempts. No time/cost interpolation.")

    fig, axes = plt.subplots(2, 4, figsize=(18, 9))
    for row_index, (dimension, xlabel) in enumerate((("nominal_context_words", "Nominal context words"), ("depth_fraction", "Assigned evidence depth"))):
        cells = report["resources"]["dimensions"][dimension]
        for ax, field, title in zip(axes[row_index], ("exact_match", "mean_seconds", "mean_estimated_usd", "mean_upstream_attempts"),
                                   ("Exact match", "Seconds / item", "Estimated USD / item", "LLM attempts / item")):
            for i, c in enumerate(CONDITIONS):
                selected = sorted((r for r in cells if r["condition"] == c), key=lambda r:r[dimension])
                ax.plot([r[dimension] for r in selected], [r[field] if r[field] is not None else np.nan for r in selected],
                        marker="o", color=COLORS[i], label=LABELS[c])
            ax.set_title(title)
            ax.set_xlabel(xlabel)
            ax.grid(alpha=.16)
            ax.set_ylim(bottom=0)
            if field == "exact_match":
                ax.set_ylim(0,1.05)
                ax.yaxis.set_major_formatter(PercentFormatter(1))
    axes[0,0].legend(fontsize=8)
    save(fig, "17_length_depth_resource_profiles", "Points pool families at observed construction settings. Connecting lines guide the eye; cells can differ in task difficulty and composition.")

    ids = [r["id"] for r in rows if r["condition"] == CONDITIONS[0]]
    lookup = {(r["id"],r["condition"]):r for r in rows}
    fig, axes = plt.subplots(1, 4, figsize=(17, max(8, len(ids)*.3)))
    for ax, field, title in zip(axes, ("elapsed_seconds", "estimated_usd", "upstream_attempts", "total_tokens"),
                               ("Wall seconds", "Estimated USD", "LLM attempts", "Tokens")):
        values = np.array([[lookup[(item,c)][field] if lookup[(item,c)][field] is not None else np.nan for c in CONDITIONS] for item in ids])
        plotted = ax.imshow(np.ma.masked_invalid(values), aspect="auto", cmap="YlGnBu")
        ax.set_xticks(range(3), labels, rotation=25, ha="right", fontsize=8)
        ax.set_yticks(range(len(ids)), ids if ax is axes[0] else [], fontsize=7)
        ax.set_title(title)
        for y in range(len(ids)):
            for x in range(3):
                value = values[y,x]
                text = "?" if not math.isfinite(value) else (f"{value:.5f}" if field == "estimated_usd" else f"{value:.0f}")
                ax.text(x, y, text, ha="center", va="center", fontsize=6, color="#0f172a",
                        bbox={"facecolor":"white", "alpha":.65, "edgecolor":"none", "pad":.4})
        fig.colorbar(plotted, ax=ax, fraction=.035, pad=.03)
    save(fig, "18_per_item_resource_audit", "Dataset order retained; every item and method is shown. Each panel has its own units and color scale. Question-level values are in per_item.csv.")

    fig, axes = plt.subplots(1, 4, figsize=(18, 5))
    for ax, field, title in zip(axes, ("elapsed_seconds", "estimated_usd", "upstream_attempts", "total_tokens"),
                               ("Cumulative item wall seconds", "Cumulative estimated USD", "Cumulative LLM attempts", "Cumulative tokens")):
        for i, c in enumerate(CONDITIONS):
            values = [lookup[(item,c)][field] for item in ids]
            if all(v is not None for v in values):
                ax.plot(range(1,len(ids)+1), np.cumsum(values), color=COLORS[i], label=LABELS[c])
        ax.set_xlabel("Completed questions (fixed dataset order)")
        ax.set_title(title)
        ax.set_ylim(bottom=0)
        ax.grid(alpha=.18)
    axes[0].legend(fontsize=8)
    save(fig, "19_cumulative_resource_budget", "Accumulation across fixed question order, not repeated measurements or a scaling law. Wall-time sums exclude between-item/setup overhead.")

    difficulties = report["resources"]["dimensions"]["difficulty"]
    levels = list(dict.fromkeys(r["difficulty"] for r in difficulties))
    difficulty_labels = {
        "single-key retrieval":"Single-key retrieval", "three-key ordered retrieval":"Ordered retrieval (3 keys)",
        "extractive reading comprehension with same-article distractors":"Real-text QA + distractors",
        "count_16_records":"Count (16 records)", "sum_16_records":"Sum (16 records)"}
    fig, axes = plt.subplots(1, 4, figsize=(18, 6.5), sharey=True)
    for ax, field, title in zip(axes, ("exact_match", "mean_seconds", "mean_estimated_usd", "mean_upstream_attempts"),
                               ("Exact match by difficulty", "Seconds / item", "Estimated USD / item", "LLM attempts / item")):
        for i, c in enumerate(CONDITIONS):
            selected = {r["difficulty"]:r for r in difficulties if r["condition"] == c}
            values = [selected[level][field] for level in levels]
            ax.barh(np.arange(len(levels))+(i-1)*.25, [v if v is not None else np.nan for v in values], height=.24, color=COLORS[i], label=LABELS[c])
        ax.set_yticks(range(len(levels)), [difficulty_labels.get(level, str(level).replace("_", " ")) or "Unspecified" for level in levels], fontsize=8)
        ax.set_title(title)
        ax.set_xlim(left=0)
        ax.grid(axis="x", alpha=.18)
        ax.set_axisbelow(True)
    axes[0].invert_yaxis()
    axes[0].xaxis.set_major_formatter(PercentFormatter(1))
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=3,
               bbox_to_anchor=(.5, .995), fontsize=9, frameon=False)
    save(fig, "20_difficulty_resource_comparison", "Difficulty labels come from dataset construction. Cells can differ in family, length and evidence depth; no causal difficulty effect is claimed.")
    return files


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fmt(value, digits=2):
    return "unknown" if value is None else f"{value:,.{digits}f}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--input-usd-per-million", type=float, required=True)
    parser.add_argument("--output-usd-per-million", type=float, required=True)
    parser.add_argument("--pricing-source", default="User-supplied uniform rate scenario")
    args = parser.parse_args(argv)
    manifest = json.loads(args.run_manifest.read_text(encoding="utf-8"))
    if manifest.get("status") != "complete":
        raise ValueError("Detailed analysis requires a completed run manifest.")
    payload = args.dataset.read_bytes()
    sha = hashlib.sha256(payload).hexdigest()
    if manifest.get("dataset_sha256") != sha:
        raise ValueError("Dataset hash differs from run manifest.")
    runs, paths = quality.select_runs(args.run_manifest.parent, args.run_manifest)
    report, scored = quality.build_analysis(json.loads(payload), runs, sha)
    rows = resource_rows(runs, scored, args.input_usd_per_million, args.output_usd_per_million)
    report["dataset"] = {"path":str(args.dataset), "sha256":sha}
    report["source_files"] = [{"condition":r["condition"], "path":str(p), "sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for r,p in zip(runs,paths)]
    report["run_manifest"] = {k:manifest[k] for k in quality.PUBLIC_MANIFEST_KEYS if k in manifest}
    report["run_manifest"]["profile"] = {k:v for k,v in manifest.get("profile",{}).items() if k in quality.PUBLIC_PROFILE_KEYS}
    report["run_manifest"]["method_order"] = manifest.get("method_order")
    from src import efficiency
    implementation = (Path(__file__).resolve(), Path(quality.__file__).resolve(), Path(efficiency.__file__).resolve())
    report["analysis_provenance"] = {
        "created_at":datetime.now(timezone.utc).isoformat(),
        "source_sha256":{str(p.relative_to(Path(__file__).resolve().parents[1])):
                         hashlib.sha256(p.read_bytes()).hexdigest() for p in implementation},
        "run_manifest_sha256":hashlib.sha256(args.run_manifest.read_bytes()).hexdigest()}
    dimensions = {key:grouped_rows(rows,key) for key in ("nominal_context_words", "depth_fraction", "difficulty")}
    report["resources"] = {"coverage_note":NOTE,
        "pricing":{"input_usd_per_million":args.input_usd_per_million,
                   "output_usd_per_million":args.output_usd_per_million,
                   "source":args.pricing_source, "status":"uniform_uncached_token_rate_estimate"},
        "methods":{c:summarize([r for r in rows if r["condition"] == c]) for c in CONDITIONS},
        "by_family":grouped_rows(rows,"dataset_family"), "dimensions":dimensions}
    # Use the same retained-resource accounting in the original eight figures.
    for c, r in report["resources"]["methods"].items():
        report["methods"][c].update(recorded_prompt_tokens=r["prompt_tokens"],
            recorded_completion_tokens=r["completion_tokens"], recorded_total_tokens=r["total_tokens"],
            recorded_upstream_calls=r["upstream_attempts"], coverage_note=NOTE)
    report["resource_note"] = NOTE
    args.output_dir.mkdir(parents=True, exist_ok=True)
    figures = quality.create_figures(report, rows, args.output_dir)
    figures += create_figures(report, rows, args.output_dir)
    quality.write_artifacts(report, rows, args.output_dir, figures)
    write_csv(args.output_dir / "benchmark_resources.csv", report["resources"]["by_family"])
    for dimension, cells in dimensions.items():
        write_csv(args.output_dir / (dimension + "_resources.csv"), cells)
    write_csv(args.output_dir / "method_resources.csv", [{"condition":c, **r} for c,r in report["resources"]["methods"].items()])
    lines = ["# Detailed quality and resource analysis", "", NOTE, "",
        f"Run: `{manifest.get('run_id')}`. {report['num_examples']} questions per method; one fresh evaluation, no repeated pass.", "",
        f"Pricing: input ${args.input_usd_per_million:g} and output ${args.output_usd_per_million:g} per million tokens. Source: {args.pricing_source}.", "",
        "| Method | Exact matches | Mean / p50 / p95 seconds | Total item seconds | Input / output tokens | Logical calls / physical attempts / retries | Estimated USD | USD / correct |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c,r in report["resources"]["methods"].items():
        lines.append(f"| {LABELS[c]} | {r['correct']}/{r['num_examples']} ({r['exact_match']:.1%}) | "
                     + " / ".join(fmt(r[k]) for k in ("mean_seconds","p50_seconds","p95_seconds"))
                     + f" | {fmt(r['total_seconds'])} | {fmt(r['prompt_tokens'],0)} / {fmt(r['completion_tokens'],0)} | "
                     + " / ".join(fmt(r[k],0) for k in ("logical_upstream_calls","upstream_attempts","retry_attempts"))
                     + f" | {fmt(r['estimated_usd'],6)} | {fmt(r['estimated_usd_per_correct'],6)} |")
    lines += ["", "## Benchmark comparisons", "",
              "| Benchmark | Method | Exact matches | Mean seconds | Tokens/item | LLM attempts/item | Estimated USD/item | Failures |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in report["resources"]["by_family"]:
        lines.append(f"| {quality.FAMILY_LABELS.get(r['dataset_family'],r['dataset_family'])} | {LABELS[r['condition']]} | {r['correct']}/{r['num_examples']} | {fmt(r['mean_seconds'])} | {fmt(r['mean_total_tokens'],1)} | {fmt(r['mean_upstream_attempts'])} | {fmt(r['mean_estimated_usd'],6)} | {r['execution_failures']} |")
    lines += ["", "## Interpretation and provenance", "",
        "Primary scores use the frozen strict QA exact-match rules. The separately disclosed ordered-list diagnostic does not replace those scores. "
        "Paired outcomes, exact p-values, Holm correction and configuration coverage are in [analysis.md](analysis.md). "
        "Token F1 is order-insensitive; it is not a test of list ordering.", "",
        "Methods were executed sequentially in the recorded method order; provider conditions and unequal client pacing can affect latency. "
        "Item-time sums omit setup and between-item overhead. No between-run confidence intervals are available from one evaluation.", "",
        "The inference source hashes were frozen before execution in the run manifest. This offline analyzer was added during that evaluation; "
        "its current code hash and the input file hashes are recorded in summary.json. Inference code was unchanged during execution.", "",
        "[Graph gallery](index.md) · [Machine-readable report](summary.json) · [Per-item metrics](per_item.csv) · [Per-method metrics](method_resources.csv) · [Per-benchmark metrics](benchmark_resources.csv)", ""]
    (args.output_dir / "detailed_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    index = args.output_dir / "index.md"
    index.write_text(index.read_text(encoding="utf-8").replace("[Full analysis]", "[Detailed resource report](detailed_analysis.md) · [Full analysis]"), encoding="utf-8")
    print(json.dumps({"run_id":manifest.get("run_id"), "figures":len(figures), "methods":report["resources"]["methods"],
                      "report":str(args.output_dir / "detailed_analysis.md")},indent=2))
    return report


if __name__ == "__main__":
    main()
