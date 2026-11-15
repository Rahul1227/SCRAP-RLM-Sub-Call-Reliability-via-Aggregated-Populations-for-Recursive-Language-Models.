"""Plan or execute a fixed, counterbalanced series of matched comparisons.

Default only prints a plan. --execute starts paid/provider model requests.
Replications measure stochastic stability on the same items; they do not add
independent questions or justify treating repeated predictions as new items.
"""

import argparse
from datetime import datetime, timezone
from itertools import permutations
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

from experiments.run_multibench import COMMANDS, source_hashes, verify_run
from src.multibench import PROFILE, ROOT, digest, write_json


def build_plan(split: str, repeats: int, run_id: str, output_root: Path) -> dict:
    if repeats < 1:
        raise ValueError("repeats must be positive")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id):
        raise ValueError("run-id must be a plain identifier without path separators")
    if split not in {"dev", "eval"}:
        raise ValueError("invalid split")
    dataset = ROOT / "data" / f"multibench_{split}.json"
    payload = dataset.read_bytes()
    fingerprint = digest(payload)
    frozen = json.loads((ROOT / "data/multibench_manifest.json").read_text(encoding="utf-8"))
    if frozen[f"{split}_sha256"] != fingerprint:
        raise ValueError("Dataset differs from frozen construction manifest")
    rows = json.loads(payload)
    if not rows or any(row["split"] != split for row in rows):
        raise ValueError("Empty or mismatched split")
    orders = list(permutations(COMMANDS))
    children = []
    for index in range(repeats):
        child_id = f"{run_id}_rep{index + 1:03d}"
        order = list(orders[index % len(orders)])
        manifest_path = output_root.resolve() / "metrics" / f"multibench_{split}" / child_id / "run_manifest.json"
        command = [sys.executable, "-m", "experiments.run_multibench", "--split", split,
                   "--run-id", child_id, "--output-root", str(output_root.resolve()),
                   "--method-order", *order]
        children.append({"replication": index + 1, "run_id": child_id, "method_order": order,
                         "manifest": str(manifest_path), "command": command, "status": "planned"})
    return {"schema_version": 1, "run_id": run_id, "split": split, "repeats": repeats,
            "examples_per_method_per_replication": len(rows), "dataset_sha256": fingerprint,
            "dataset": str(dataset.resolve()), "profile": dict(PROFILE), "source_sha256": source_hashes(),
            "minimum_upstream_calls": len(rows) * 11 * repeats,
            "fully_counterbalanced": repeats % len(orders) == 0,
            "design_note": "All six method permutations cycle deterministically; full balance requires multiples of six. Sampling seeds are unchanged; hosted calls may remain nondeterministic. Repeated items are not independent samples.",
            "status": "planned", "runs": children}


def execute_plan(plan: dict, output_root: Path) -> Path:
    """Persist the complete plan before running; never overwrite or resample."""
    series = output_root.resolve() / "metrics" / "repeated" / plan["run_id"]
    # Check every destination before making any requests.
    if series.exists() or any(Path(run["manifest"]).parent.exists() for run in plan["runs"]):
        raise ValueError("A series or child directory already exists; preserve it and choose a new run ID")
    rows = json.loads(Path(plan["dataset"]).read_bytes())
    if digest(Path(plan["dataset"]).read_bytes()) != plan["dataset_sha256"]:
        raise ValueError("Dataset changed after planning")
    if source_hashes() != plan["source_sha256"]:
        raise ValueError("Source changed after planning")
    series.mkdir(parents=True, exist_ok=False)
    destination = series / "series_manifest.json"
    plan.update(status="running", started_at=datetime.now(timezone.utc).isoformat())
    write_json(destination, plan)
    try:
        for run in plan["runs"]:
            if source_hashes() != plan["source_sha256"]:
                raise ValueError("Source changed during repeated experiment")
            run["status"] = "running"
            write_json(destination, plan)
            subprocess.run(run["command"], cwd=ROOT, check=True)
            child = json.loads(Path(run["manifest"]).read_text(encoding="utf-8"))
            if (child.get("status") != "complete" or child.get("dataset_sha256") != plan["dataset_sha256"]
                    or child.get("source_sha256") != plan["source_sha256"]
                    or child.get("profile") != plan["profile"]
                    or child.get("method_order") != run["method_order"]
                    or set(child.get("runs", {})) != set(COMMANDS)):
                raise ValueError("Child comparison incomplete or differs from frozen series plan")
            for condition, path in child["runs"].items():
                verify_run(Path(path), condition, rows, plan["dataset_sha256"])
            run["status"] = "complete"
            write_json(destination, plan)
        plan.update(status="complete", completed_at=datetime.now(timezone.utc).isoformat())
    except BaseException as exc:
        plan.update(status="interrupted", error=f"{type(exc).__name__}: {exc}")
        # Inference failures inside a completed child remain in its denominator.
        # Process/validation failures stop the series without automatic reruns.
        for run in plan["runs"]:
            if run["status"] == "running":
                run["status"] = "interrupted"
        raise
    finally:
        write_json(destination, plan)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "eval"), default="dev")
    parser.add_argument("--repeats", type=int, default=6)
    parser.add_argument("--run-id", default="repeated_" + datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:8])
    parser.add_argument("--output-root", type=Path, default=ROOT / "results")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Execute all planned model requests")
    mode.add_argument("--dry-run", action="store_true", help="Print plan only (the default)")
    args = parser.parse_args()
    plan = build_plan(args.split, args.repeats, args.run_id, args.output_root)
    print(json.dumps(plan, indent=2), flush=True)
    if args.execute:
        print(f"Series manifest: {execute_plan(plan, args.output_root)}", flush=True)


if __name__ == "__main__":
    main()
