"""Render a matched three-way evaluation as PNG charts, without API calls."""

import argparse
import json
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from experiments.compare_runs import compare_runs

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONDITIONS = ("baseline_rlm", "baseline_rsa_long_context", "combined")
LABELS = ("RLM", "RSA", "Combined")
COLORS = ("#367BA5", "#D79935", "#7860A4")


def load_evaluation(comparison_path: Path) -> tuple[dict, list[dict], list[Path]]:
    comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
    source_files = comparison.get("source_files", [])
    if len(source_files) != 3:
        raise ValueError("Comparison must reference exactly three source_files; run experiments.compare_runs first.")
    paths = []
    for source in source_files:
        path = Path(source.replace("\\", "/"))
        candidates = [path] if path.is_absolute() else [comparison_path.parent / path, PROJECT_ROOT / path, path]
        resolved = next((candidate.resolve() for candidate in candidates if candidate.is_file()), None)
        if resolved is None:
            raise ValueError(f"Source metrics file not found: {path.name}")
        paths.append(resolved)
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    refreshed = compare_runs(runs)
    if [row["id"] for row in comparison.get("examples", [])] != [row["id"] for row in refreshed["examples"]]:
        raise ValueError("Comparison example selection is stale; regenerate experiments.compare_runs.")
    for run in runs:
        for row in run["examples"]:
            elapsed = row.get("elapsed_seconds")
            if not isinstance(elapsed, (int, float)) or not 0 <= elapsed < float("inf"):
                raise ValueError(f"Missing or invalid elapsed_seconds in {run['condition']}: {row['id']}")
    return refreshed, runs, paths


def outcome_category(row: dict, strict_correct: bool) -> str:
    if row.get("execution_failed") or row.get("error_type"):
        return "Recorded execution error"
    prediction = row["prediction"].strip()
    if not prediction or "```" in prediction or prediction.startswith(("Error:", "[ERROR:")):
        return "Empty / code / error output"
    return "Strict correct" if strict_correct else "Other incorrect answer"


def derive_metrics(report: dict, runs: list[dict]) -> dict:
    data = {"num_examples": report["num_examples"], "methods": {}, "paired": report["combined_vs_baselines"]}
    for condition, run in zip(CONDITIONS, runs):
        correct = [row["strict_correct"][condition] for row in report["examples"]]
        categories = Counter(outcome_category(row, exact) for row, exact in zip(run["examples"], correct))
        tier_groups = {}
        for row, exact in zip(run["examples"], correct):
            tier_match = re.search(r"_(short|medium|long)_", row["id"])
            tier = tier_match.group(1) if tier_match else ("compact" if row.get("task_type") == "compact_qa" else "other")
            tier_groups.setdefault(tier, []).append(exact)
        data["methods"][condition] = {
            **report["summary"][condition], "correct": correct,
            "latencies": [row["elapsed_seconds"] for row in run["examples"]],
            "outcomes": dict(categories),
            "verification": dict(Counter("Exactly one" if row.get("rlm_subcalls", 0) == 1 else
                                         "Multiple" if row.get("rlm_subcalls", 0) > 1 else
                                         "None recorded" for row in run["examples"])),
            "tiers": {tier: {"correct": sum(values), "count": len(values)} for tier, values in tier_groups.items()},
        }
    data["example_labels"] = [row["id"].replace("s_niah_real_", "") for row in report["examples"]]
    return data


def proxy_log_summary(log_path: Path, combined_path: Path, run: dict) -> dict:
    match = re.fullmatch(r"combined_(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})\.json", combined_path.name)
    if not log_path.is_file() or not match or not run.get("created_at"):
        return {}
    start = datetime.strptime(match.group(1), "%Y-%m-%d_%H-%M-%S")
    end = datetime.fromisoformat(run["created_at"]).replace(tzinfo=None)
    counts: dict[str, Counter] = {}
    events = {"Retry warnings": 0, "Fallback switches": 0}
    with log_path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            timestamp_match = re.match(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
            if not timestamp_match:
                continue
            timestamp = datetime.strptime(timestamp_match.group(1), "%Y-%m-%d %H:%M:%S")
            if not start <= timestamp <= end:
                continue
            if "WARNING src.nim_client" in line:
                events["Retry warnings"] += int("retrying in" in line)
                events["Fallback switches"] += int("switching" in line)
            request = re.search(r'HTTP Request: POST (\S+) "HTTP/\S+ (\d{3})', line)
            if not request:
                continue
            host = urlparse(request.group(1)).hostname
            provider = {"api.groq.com": "Groq", "integrate.api.nvidia.com": "NVIDIA NIM"}.get(host)
            if provider:
                counts.setdefault(provider, Counter())[request.group(2)] += 1
    return {"http_statuses": {provider: dict(values) for provider, values in counts.items()},
            "events": events, "window_start": start.isoformat(), "window_end": end.isoformat()}


def generate_charts(data: dict, output_dir: Path) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".matplotlib"))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import ListedColormap
        from matplotlib.ticker import MaxNLocator, PercentFormatter
    except ImportError as exc:
        raise ValueError("Matplotlib is required. Activate thesis-rlm and run pip install -r requirements.txt.") from exc
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titleweight": "bold", "figure.facecolor": "white",
                         "savefig.facecolor": "white"})
    methods = [data["methods"][name] for name in CONDITIONS]
    count = data["num_examples"]
    files = []

    def save(fig, name: str, note: str) -> None:
        fig.text(0.02, 0.015, note, fontsize=8, color="#525B66", va="bottom")
        fig.tight_layout(rect=(0, 0.075, 1, 1))
        filename = f"{name}.png"
        fig.savefig(output_dir / filename, dpi=180)
        (output_dir / f"{name}.svg").unlink(missing_ok=True)
        files.append(filename)
        plt.close(fig)

    def percent_axis(ax) -> None:
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis="y", alpha=0.18)
        ax.set_axisbelow(True)

    def score_bars(ax) -> None:
        for offset, key, label, color in ((-0.19, "legacy_accuracy", "Existing scorer", "#C1C9D2"),
                                           (0.19, "strict_exact_match", "Strict exact match", "#367BA5")):
            bars = ax.bar([x + offset for x in range(3)], [m[key] for m in methods], 0.36, label=label, color=color)
            ax.bar_label(bars, labels=[f"{m[key]:.1%}" for m in methods], padding=3, fontsize=9)
        ax.set_xticks(range(3), LABELS)
        percent_axis(ax)
        ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.10), ncol=2)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    score_bars(axes[0])
    axes[0].set_title("Answer accuracy")
    bars = axes[1].bar(LABELS, [m["token_f1"] for m in methods], color=COLORS)
    axes[1].bar_label(bars, labels=[f"{m['token_f1']:.1%}" for m in methods], padding=3)
    percent_axis(axes[1])
    axes[1].set_title("Mean answer token F1")
    save(fig, "01_accuracy_and_f1", f"Same {count} items per method. Existing scorer permits substring matches; strict EM does not. One run; no general superiority claim.")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    latencies = [m["latencies"] for m in methods]
    axes[0].boxplot(latencies, positions=range(3), widths=0.45, showfliers=False)
    for i, values in enumerate(latencies):
        axes[0].scatter([i + (j - (len(values) - 1) / 2) * 0.018 for j in range(len(values))], values,
                        color=COLORS[i], alpha=0.75, s=22, zorder=3)
    axes[0].set_xticks(range(3), LABELS)
    axes[0].set_ylabel("Seconds per item")
    axes[0].set_title("Latency distribution, including failures")
    for label, method, color in zip(LABELS, methods, COLORS):
        axes[1].plot(range(count), method["latencies"], marker="o", markersize=4, label=label, color=color)
    axes[1].set_xticks(range(count), data["example_labels"], rotation=65, ha="right", fontsize=8)
    axes[1].set_title("Latency by benchmark item")
    axes[1].set_ylabel("Seconds")
    axes[1].legend(frameon=False)
    for ax in axes:
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", alpha=0.18)
    save(fig, "02_latency", "Times include provider throttling, retries and failures; they are not isolated inference-speed measurements.")

    fig, ax = plt.subplots(figsize=(max(10, count * 0.7), 4.2))
    matrix = [m["correct"] for m in methods]
    ax.imshow(matrix, cmap=ListedColormap(["#E2E5E9", "#367BA5"]), vmin=0, vmax=1, aspect="auto")
    for y, values in enumerate(matrix):
        for x, correct in enumerate(values):
            ax.text(x, y, "1" if correct else "0", ha="center", va="center", color="white" if correct else "#5B6269")
    ax.set_xticks(range(count), data["example_labels"], rotation=50, ha="right", fontsize=9)
    ax.set_yticks(range(3), [f"{label} ({sum(m['correct'])}/{count})" for label, m in zip(LABELS, methods)])
    ax.set_title("Per-item correctness under strict exact match")
    save(fig, "03_correctness_heatmap", "1 = correct; 0 = incorrect, malformed, empty or failed. All benchmark items remain in the denominator.")

    categories = ("Strict correct", "Other incorrect answer", "Empty / code / error output", "Recorded execution error")
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.3))
    bottoms = [0, 0, 0]
    for category, color in zip(categories, ("#367BA5", "#B7C0C8", "#E9B45E", "#B65D5B")):
        values = [m["outcomes"].get(category, 0) for m in methods]
        bars = axes[0].bar(LABELS, values, bottom=bottoms, label=category, color=color)
        axes[0].bar_label(bars, labels=[str(v) if v else "" for v in values], label_type="center", fontsize=9)
        bottoms = [a + b for a, b in zip(bottoms, values)]
    axes[0].legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    axes[0].set_title("Answer and execution outcomes")
    axes[0].set_ylabel("Items (mutually exclusive categories)")
    bottoms = [0, 0]
    for category, color in zip(("Exactly one", "None recorded", "Multiple"), ("#367BA5", "#E9B45E", "#B65D5B")):
        values = [methods[i]["verification"].get(category, 0) for i in (0, 2)]
        bars = axes[1].bar(("RLM", "Combined"), values, bottom=bottoms, color=color, label=category)
        axes[1].bar_label(bars, labels=[str(v) if v else "" for v in values], label_type="center")
        bottoms = [a + b for a, b in zip(bottoms, values)]
    axes[1].set_title("Recorded verification-call count")
    axes[1].legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)
    for ax in axes:
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_ylim(0, count + 1)
    save(fig, "04_reliability_and_verification", "Output categories expose failures missed by execution flags. No recorded call can include a failed call; passage quality is not validated. RSA has no RLM protocol.")

    tiers = [tier for tier in ("short", "medium", "long", "compact", "other") if any(tier in m["tiers"] for m in methods)]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, (method, label, color) in enumerate(zip(methods, LABELS, COLORS)):
        values = [method["tiers"].get(tier, {"correct": 0, "count": 0}) for tier in tiers]
        bars = ax.bar([x + (i - 1) * 0.25 for x in range(len(tiers))],
                      [v["correct"] / v["count"] if v["count"] else 0 for v in values], width=0.23, color=color, label=label)
        ax.bar_label(bars, labels=[f"{v['correct']}/{v['count']}" if v["count"] else "N/A" for v in values], padding=3)
    ax.set_xticks(range(len(tiers)), [tier.title() for tier in tiers])
    ax.set_title("Strict accuracy by context tier")
    percent_axis(ax)
    ax.legend(frameon=False)
    save(fig, "05_context_tiers", "Groups use benchmark tiers or compact task type. Counts include failed items; small group sizes limit conclusions.")

    fig, ax = plt.subplots(figsize=(9, 4.7))
    bottoms = [0, 0]
    controls = CONDITIONS[:2]
    for key, color in (("wins", "#367BA5"), ("ties", "#CBD1D7"), ("losses", "#B65D5B")):
        values = [data["paired"][control][key] for control in controls]
        bars = ax.barh(("Combined vs RLM", "Combined vs RSA"), values, left=bottoms, color=color, label=key.title())
        ax.bar_label(bars, labels=[str(v) if v else "" for v in values], label_type="center")
        bottoms = [a + b for a, b in zip(bottoms, values)]
    ax.set_xlabel("Paired benchmark items (strict exact match)")
    ax.set_xlim(0, count)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_title("Where combined gains and loses")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.15))
    p_text = "; ".join(f"vs {label}: p={data['paired'][control]['paired_exact_p_value_two_sided']:.3g}" for label, control in zip(LABELS, controls))
    save(fig, "06_paired_comparisons", f"Two-sided exact paired tests, unadjusted: {p_text}. One small benchmark run does not establish general superiority.")

    proxy = methods[2].get("proxy")
    if proxy:
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
        failed = proxy.get("failures", 0)
        completed = max(0, proxy.get("requests", 0) - failed)
        bars = axes[0].bar(("Completed", "Failed"), (completed, failed), color=("#367BA5", "#B65D5B"))
        axes[0].bar_label(bars, padding=3)
        axes[0].set_title("Combined proxy requests")
        axes[0].set_ylabel("HTTP requests, including client retries")
        bars = axes[1].bar(("Completed upstream\nlogical calls",), (proxy.get("upstream_calls", 0),), color=COLORS[2], width=0.4)
        axes[1].bar_label(bars, padding=3)
        axes[1].set_title("Recorded aggregation workload")
        for ax in axes:
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            ax.margins(y=0.2)
        save(fig, "07_proxy_accounting", "Completed calls exclude retries and partial failed work. Usage provenance is recorded in the metric files; no billed-cost comparison is made.")

    statuses = data.get("provider_http_statuses", {})
    if statuses:
        codes = sorted({code for provider in statuses.values() for code in provider})
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.7), gridspec_kw={"width_ratios": [1.6, 1]})
        ax = axes[0]
        for i, (provider, values) in enumerate(statuses.items()):
            offset = (i - (len(statuses) - 1) / 2) * 0.35
            bars = ax.bar([x + offset for x in range(len(codes))], [values.get(code, 0) for code in codes],
                          width=0.32, label=provider)
            ax.bar_label(bars, labels=[str(values.get(code, 0)) if values.get(code, 0) else "" for code in codes], padding=3)
        ax.set_xticks(range(len(codes)), [f"HTTP {code}" for code in codes])
        ax.set_ylabel("Logged upstream HTTP responses")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title("Provider responses during the combined run")
        ax.legend(frameon=False)
        events = data.get("proxy_log_events", {})
        bars = axes[1].bar(list(events), list(events.values()), color=("#D79935", "#7860A4"))
        axes[1].bar_label(bars, padding=3)
        axes[1].set_title("Client events in the proxy log")
        axes[1].yaxis.set_major_locator(MaxNLocator(integer=True))
        axes[1].set_ylim(0, max(events.values(), default=0) + 1)
        save(fig, "08_provider_http_statuses", "Proxy log only, filtered to the combined run's timestamps. Includes retries; excludes root/RSA calls and failures without an HTTP response.")
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path, default=PROJECT_ROOT / "results/metrics/three_way_comparison.json")
    parser.add_argument("--output-dir", type=Path, help="Defaults to a dataset folder beneath results/graphs")
    parser.add_argument("--proxy-log", type=Path, default=PROJECT_ROOT / "results/logs/proxy_server.log")
    args = parser.parse_args()
    if args.output_dir is None:
        group = args.comparison.parent.name
        if args.comparison.parent.resolve() == (PROJECT_ROOT / "results/metrics").resolve():
            group = "historical_eval" if args.comparison.name == "three_way_comparison.json" else args.comparison.stem
        args.output_dir = PROJECT_ROOT / "results/graphs" / group
    try:
        report, runs, paths = load_evaluation(args.comparison)
        data = derive_metrics(report, runs)
        log_summary = proxy_log_summary(args.proxy_log, paths[2], runs[2])
        data["provider_http_statuses"] = log_summary.get("http_statuses", {})
        data["proxy_log_events"] = log_summary.get("events", {})
        data["proxy_log_window"] = {key: log_summary[key] for key in ("window_start", "window_end") if key in log_summary}
        files = generate_charts(data, args.output_dir)
        manifest = {"source_comparison": str(args.comparison.resolve()),
                    "source_metrics": [str(path) for path in paths], "charts": files,
                    "data": data, "note": "No API calls. No billed-cost claim; source predictions are unchanged."}
        (args.output_dir / "chart_data.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        gallery = ["# Evaluation charts", "", f"Matched items per method: {data['num_examples']}. Charts are saved as PNG only.", ""]
        for filename in files:
            if filename.endswith(".png"):
                gallery.extend([f"## {filename[3:-4].replace('_', ' ').title()}", "",
                                f"![{filename}]({filename})", ""])
        gallery.extend(["Charts retain failed items and distinguish strict scoring, legacy scoring and incomplete call accounting.", ""])
        (args.output_dir / "index.md").write_text("\n".join(gallery), encoding="utf-8")
        graph_root = PROJECT_ROOT / "results/graphs"
        if args.output_dir.resolve().parent == graph_root.resolve():
            links = [f"- [{folder.name.replace('_', ' ').title()}]({folder.name}/index.md)"
                     for folder in sorted(graph_root.iterdir()) if folder.is_dir() and (folder / "index.md").is_file()]
            (graph_root / "index.md").write_text("# Evaluation chart galleries\n\n" + "\n".join(links) + "\n", encoding="utf-8")
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        parser.exit(1, f"Could not generate charts: {exc}\n")
    print(f"Saved {len(files)} PNG charts to {args.output_dir.resolve()}")
    print(f"Gallery: {args.output_dir.resolve() / 'index.md'}")


if __name__ == "__main__":
    main()
