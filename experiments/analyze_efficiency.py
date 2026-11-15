"""Rebuild a recorded resource comparison without model calls or guessed prices."""

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from experiments import analyze_multibench
from experiments import compare_runs as comparison_module
from src import efficiency
from src.persistence import atomic_write_json


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def create_figure(report, path):
    with tempfile.TemporaryDirectory(prefix="thesis-efficiency-mpl-") as cache:
        previous = os.environ.get("MPLCONFIGDIR")
        os.environ["MPLCONFIGDIR"] = cache
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            methods = report["methods"]
            conditions = list(methods)
            labels = [analyze_multibench.LABELS.get(name, name) for name in conditions]
            fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
            for offset, (field, label) in enumerate((("mean_elapsed_seconds", "Mean"),
                                                     ("p50_elapsed_seconds", "p50"),
                                                     ("p95_elapsed_seconds", "p95"))):
                for index, condition in enumerate(conditions):
                    value = methods[condition][field]
                    if value is not None:
                        axes[0].bar(index + (offset - 1) * .24, value, width=.23,
                                    label=label if index == 0 else None,
                                    color=("#2878A5", "#D48A25", "#7954A2")[offset])
            axes[0].set_title("Item latency (seconds)")
            axes[0].legend()
            for axis, field, title in ((axes[1], "tokens_per_correct", "Recorded tokens / correct answer"),
                                       (axes[2], "upstream_attempts_per_correct", "Recorded attempts / correct answer")):
                for index, condition in enumerate(conditions):
                    value = methods[condition][field]
                    if value is not None:
                        axis.bar(index, value, color=analyze_multibench.COLORS[index % 3])
                axis.set_title(title)
            for axis in axes:
                axis.set_xticks(range(len(conditions)), labels)
                axis.set_ylim(bottom=0)
                axis.spines[["top", "right"]].set_visible(False)
                axis.grid(axis="y", alpha=.2)
                axis.set_axisbelow(True)
            fig.suptitle("Quality has a resource cost: matched compact evaluation", fontsize=14)
            fig.text(.5, .015, "Unknown values are blank. Attempts may omit direct retries; latency includes pacing.",
                     ha="center", fontsize=9)
            fig.tight_layout(rect=(0, .05, 1, .94))
            fig.savefig(path, dpi=160)
            plt.close(fig)
        finally:
            if previous is None:
                os.environ.pop("MPLCONFIGDIR", None)
            else:
                os.environ["MPLCONFIGDIR"] = previous


def _format(value, digits=2):
    return "unknown" if value is None else f"{value:,.{digits}f}"


def markdown(report):
    lines = ["# Recorded efficiency review", "",
             "This is a descriptive reanalysis of the selected matched run. It does not establish superiority, "
             "causal efficiency gains, or generalization. The original primary scoring and all failed items are retained.", "",
             "| Method | Correct | Mean s | p50 s | p95 s | Tokens | Upstream attempts | Tokens/correct | Attempts/correct | Estimated USD |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for condition, value in report["methods"].items():
        lines.append("| " + " | ".join([
            analyze_multibench.LABELS.get(condition, condition), f"{value['correct']}/{value['num_examples']}",
            *[_format(value[key]) for key in ("mean_elapsed_seconds", "p50_elapsed_seconds", "p95_elapsed_seconds")],
            _format(value["recorded_total_tokens"], 0), _format(value["recorded_upstream_attempts"], 0),
            _format(value["tokens_per_correct"]), _format(value["upstream_attempts_per_correct"]),
            _format(value["estimated_recorded_usd"], 6)]) + " |")
    lines += ["", report["coverage_note"], "",
              "Quantiles use " + report["quantile_definition"] + ".", "",
              *report["configuration_coverage_notes"], "",
              "## Post-hoc ordered-list diagnostic", "",
              "The primary scoring above is unchanged. A disclosed post-hoc diagnostic tolerates comma spacing "
              "for ordered identifier lists. It can remove a formatting-driven accuracy difference. "
              "Incremental resources per additional correct answer above use the primary score only.", "",
              *[f"- {analyze_multibench.LABELS.get(condition, condition)}: "
                f"{value['secondary_task_aware_correct']}/{value['num_examples']} under the diagnostic."
                for condition, value in report["posthoc_ordered_list_diagnostic"]["methods"].items()], "",
              "## Combined compared with each baseline", "",
              "Incremental resources divide the difference in total recorded work by additional correct answers. "
              "They are undefined when combined gains no correct answers. These are observed tradeoffs, not statistical tests.", "",
              "| Baseline | Additional correct | Extra item seconds | Extra tokens | Extra attempts | Seconds/additional correct |",
              "|---|---:|---:|---:|---:|---:|"]
    for name, value in report["paired_combined_deltas"].items():
        baseline = name.removeprefix("combined_vs_")
        lines.append("| " + " | ".join([analyze_multibench.LABELS.get(baseline, baseline),
            str(value["additional_correct"]), _format(value["total_item_seconds_delta"]),
            _format(value["recorded_total_tokens_delta"], 0), _format(value["recorded_upstream_attempts_delta"], 0),
            _format(value["total_item_seconds_per_additional_correct"])]) + " |")
    pricing = report["pricing"]
    lines += ["", "## Pricing and interpretation", ""]
    if pricing["input_usd_per_million"] is None:
        lines += ["USD is unknown because input/output rates were not supplied. Unknown cost does not mean free inference."]
    else:
        lines += [f"Explicit uniform pricing scenario: input USD {pricing['input_usd_per_million']}/million tokens; "
                  f"output USD {pricing['output_usd_per_million']}/million tokens. "
                  "Formula: (input tokens × input rate + output tokens × output rate) / 1,000,000. "
                  "This is neither a current price assertion nor a billing audit."]
    lines += ["", "Pareto membership is reported separately for each resource in efficiency.json. "
              "It uses observed accuracy and recorded resources only, without significance claims. "
              "An unknown resource prevents a complete frontier for that resource.", "",
              "![Latency and resources per correct answer](efficiency.png)", "",
              "Input and implementation SHA-256 hashes in efficiency.json identify the exact source files used. "
              "No API requests are made by this analysis.", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--input-usd-per-million", type=float)
    parser.add_argument("--output-usd-per-million", type=float)
    args = parser.parse_args(argv)
    # Validation happens before the output directory is created.
    runs, paths = analyze_multibench.select_runs(args.run_manifest.parent, args.run_manifest)
    sources = {path.resolve() for path in [args.dataset, args.run_manifest, *paths]}
    targets = {args.output_dir.resolve() / name for name in ("efficiency.json", "report.md", "efficiency.png")}
    if sources & targets:
        raise ValueError("Output files must differ from every selected source input.")
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    analysis, rows = analyze_multibench.build_analysis(dataset, runs, digest(args.dataset))
    report = efficiency.build_efficiency_report(runs, rows,
        input_usd_per_million=args.input_usd_per_million,
        output_usd_per_million=args.output_usd_per_million)
    report["configuration_coverage_notes"] = comparison_module.compare_runs(runs)["configuration_coverage_notes"]
    report["posthoc_ordered_list_diagnostic"] = analysis["posthoc_ordered_list_diagnostic"]
    report["provenance"] = {
        "dataset": {"filename": args.dataset.name, "sha256": digest(args.dataset)},
        "run_manifest": {"filename": args.run_manifest.name, "sha256": digest(args.run_manifest)},
        "selected_runs": [{"condition": run["condition"], "filename": path.name, "sha256": digest(path)}
                          for run, path in zip(runs, paths)],
        "implementation": [{"filename": Path(module.__file__).name, "sha256": digest(module.__file__)}
                           for module in (efficiency, analyze_multibench, comparison_module)]
                          + [{"filename": Path(__file__).name, "sha256": digest(__file__)}],
        "scoring_version": analysis["shared_config"].get("scoring_version"),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    create_figure(report, args.output_dir / "efficiency.png")
    atomic_write_json(args.output_dir / "efficiency.json", report)
    (args.output_dir / "report.md").write_text(markdown(report), encoding="utf-8")
    print(f"Saved offline efficiency review to {args.output_dir}")
    return report


if __name__ == "__main__":
    main()
