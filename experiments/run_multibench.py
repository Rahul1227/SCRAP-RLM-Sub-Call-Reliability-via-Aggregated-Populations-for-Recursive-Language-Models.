"""Run three matched methods with an isolated proxy and immutable run manifest.

Configuration is passed to child processes; your .env and earlier results stay
intact. Default is development. Evaluation must be selected explicitly.
"""

import argparse
import importlib.metadata
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from src.multibench import PROFILE, ROOT, digest, write_json

COMMANDS = {
    "baseline_rlm": ["experiments.run_baseline_rlm"],
    "baseline_rsa_long_context": ["experiments.run_baseline_rsa", "--benchmark", "long_context"],
    "combined": ["experiments.run_combined"],
}


def make_environment(split: str, dataset: Path, metrics: Path, logs: Path, port: int) -> dict[str, str]:
    env = {**os.environ, **PROFILE}
    env.update(SNIAH_BENCHMARK_PATH=str(dataset.resolve()),
               RESULTS_METRICS_DIR=str(metrics.resolve()), RESULTS_LOG_DIR=str(logs.resolve()),
               PROXY_HOST="127.0.0.1", PROXY_PORT=str(port),
               PROXY_BASE_URL=f"http://127.0.0.1:{port}/v1", PYTHONIOENCODING="utf-8")
    return env


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def source_hashes() -> dict[str, str]:
    paths = sorted((ROOT / "src").glob("*.py")) + sorted((ROOT / "experiments").glob("*.py"))
    paths += sorted((ROOT / "rlm" / "rlm").rglob("*.py"))
    paths += sorted((ROOT / "RSA" / "rewards").glob("*.py"))
    return {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in paths}


def wait_proxy(port: int, process: subprocess.Popen, timeout: float = 45) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Isolated proxy exited; inspect proxy console log")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.25)
    raise RuntimeError("Isolated proxy did not become healthy")


def verify_run(path: Path, condition: str, rows: list[dict], dataset_hash: str) -> None:
    run = json.loads(path.read_text(encoding="utf-8"))
    if run["condition"] != condition or [r["id"] for r in run["examples"]] != [r["id"] for r in rows]:
        raise ValueError(f"Incomplete or mismatched result file: {path}")
    if run["run_config"]["benchmark_sha256"] != dataset_hash:
        raise ValueError("Dataset fingerprint changed")
    for result, source in zip(run["examples"], rows):
        for key in ("question", "answer", "answer_aliases"):
            if result.get(key) != source.get(key):
                raise ValueError(f"Frozen reference mismatch: {source['id']} {key}")
    expected = {"provider": "groq", "model": PROFILE["GROQ_MODEL_NAME"],
        "reasoning_effort": "low", "allow_cross_provider_fallback": False}
    for key in ("max_completion_tokens", "max_input_characters", "max_request_token_bound",
                "population_size", "aggregation_k", "num_rounds", "aggregation_outputs_per_round",
                "aggregation_seed", "consensus_guard_min_votes"):
        expected[key] = int(PROFILE["MODEL_" + key.upper()] if key in
            {"max_completion_tokens", "max_input_characters", "max_request_token_bound"} else PROFILE[key.upper()])
    expected["aggregation_temperature"] = float(PROFILE["AGGREGATION_TEMPERATURE"])
    if condition != "baseline_rsa_long_context":
        for key in ("rlm_max_iterations", "rlm_max_depth", "rlm_max_concurrent_subcalls"):
            expected[key] = int(PROFILE[key.upper()])
    for key, value in expected.items():
        if run["run_config"].get(key) != value:
            raise ValueError(f"Run profile mismatch: {key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "eval"), default="dev")
    parser.add_argument("--output-root", type=Path, default=ROOT / "results")
    parser.add_argument("--run-id", default=datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
    parser.add_argument("--resume", type=Path, help="Resume completed conditions using their exact manifest; partial conditions are never silently rerun")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--method-order", nargs="+", choices=tuple(COMMANDS))
    parser.add_argument("--smoke", action="store_true", help="Use five frozen development items, one per family")
    parser.add_argument("--preflight-smoke", action="store_true", help="Complete a five-item development comparison before evaluation")
    args = parser.parse_args()
    order = args.method_order or list(COMMANDS)
    if len(order) != len(COMMANDS) or set(order) != set(COMMANDS):
        parser.error("--method-order must contain each method exactly once")
    if not args.run_id or Path(args.run_id).name != args.run_id or args.run_id in (".", ".."):
        parser.error("--run-id must be a single directory name")
    if args.smoke and args.split != "dev":
        parser.error("Smoke checks must use development data")
    selection = "smoke" if args.smoke else args.split
    dataset = ROOT / "data" / f"multibench_{selection}.json"
    dataset_bytes = dataset.read_bytes()
    dataset_hash = digest(dataset_bytes)
    frozen = json.loads((ROOT / "data/multibench_manifest.json").read_text(encoding="utf-8"))
    if frozen[f"{selection}_sha256"] != dataset_hash:
        raise ValueError("Dataset differs from frozen construction manifest; regenerate intentionally before evaluation")
    rows = json.loads(dataset_bytes)
    if not rows or any(r["split"] != args.split for r in rows):
        raise ValueError("Dataset contains invalid splits")
    tag = f"multibench_{selection}"
    metrics = args.output_root / "metrics" / tag / args.run_id
    logs = args.output_root / "logs" / tag / args.run_id
    manifest_path = metrics / "run_manifest.json"
    manifest = {"split": args.split, "run_id": args.run_id,
        "started_at": datetime.now(timezone.utc).isoformat(), "dataset": str(dataset),
        "dataset_sha256": dataset_hash, "profile": PROFILE, "source_sha256": source_hashes(),
        "minimum_upstream_calls": len(rows) * 11, "runs": {}, "status": "planned",
        "method_order": order, "runtime": {"python": sys.version,
            "packages": {name: importlib.metadata.version(name) for name in
                         ("openai", "python-dotenv", "fastapi", "uvicorn", "requests", "matplotlib")}}}
    if args.resume:
        manifest_path = args.resume.resolve()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        saved_order = manifest.get("method_order", list(COMMANDS))
        if args.method_order is not None and order != saved_order:
            raise ValueError("Resume requires identical method order")
        order = saved_order
        if manifest["dataset_sha256"] != dataset_hash or manifest["split"] != args.split or manifest["profile"] != PROFILE:
            raise ValueError("Resume requires identical dataset, split and profile")
        if manifest["source_sha256"] != source_hashes():
            raise ValueError("Source changed since frozen run; use a new run ID")
        metrics = manifest_path.parent
        logs = args.output_root / "logs" / tag / manifest["run_id"]
    elif metrics.exists():
        raise ValueError("Run directory already exists; use --resume to inspect/continue")
    print(json.dumps({"split": args.split, "examples": len(rows), "minimum_upstream_calls": len(rows) * 11,
                      "metrics": str(metrics), "profile": PROFILE, "method_order": order}, indent=2), flush=True)
    if args.dry_run:
        return
    if args.preflight_smoke:
        if args.split != "eval" or args.smoke or args.resume:
            parser.error("--preflight-smoke requires a new evaluation run")
        subprocess.run([sys.executable, "-m", "experiments.run_multibench", "--split", "dev", "--smoke",
                        "--run-id", args.run_id + "_preflight", "--output-root", str(args.output_root)],
                       cwd=ROOT, check=True)
        smoke_manifest_path = args.output_root / "metrics" / "multibench_smoke" / (args.run_id + "_preflight") / "run_manifest.json"
        smoke_manifest = json.loads(smoke_manifest_path.read_text(encoding="utf-8"))
        for path in smoke_manifest["runs"].values():
            smoke_run = json.loads(Path(path).read_text(encoding="utf-8"))
            if any(row.get("execution_failed") or row.get("error_type") for row in smoke_run["examples"]):
                raise RuntimeError("Development execution failure; fix it before starting evaluation")
        manifest["development_preflight_manifest"] = str(smoke_manifest_path)
    metrics.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    snapshot_path = metrics / "dataset.json"
    if snapshot_path.exists() and snapshot_path.read_bytes() != dataset_bytes:
        raise ValueError("Frozen run input snapshot differs")
    snapshot_path.write_bytes(dataset_bytes)
    manifest["dataset_snapshot"] = str(snapshot_path.resolve())
    write_json(manifest_path, manifest)
    port = free_port()
    env = make_environment(args.split, snapshot_path, metrics, logs, port)
    proxy = None
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        for condition in order:
            command = COMMANDS[condition]
            if condition in manifest["runs"]:
                verify_run(Path(manifest["runs"][condition]), condition, rows, dataset_hash)
                continue
            if list(metrics.glob(f"{condition}_2*.json")):
                raise RuntimeError(f"Partial {condition} exists. Preserve it and use a new run ID; no automatic resampling.")
            if condition == "combined":
                proxy_log = (logs / "proxy_console.log").open("w", encoding="utf-8")
                proxy = subprocess.Popen([sys.executable, "-m", "src.proxy_server"], cwd=ROOT, env=env,
                    stdout=proxy_log, stderr=subprocess.STDOUT, creationflags=flags)
                wait_proxy(port, proxy)
            manifest.update(status="running", active_condition=condition)
            write_json(manifest_path, manifest)
            print(f"Running {condition}; console log: {logs / (condition + '.log')}", flush=True)
            with (logs / f"{condition}.log").open("w", encoding="utf-8") as log:
                subprocess.run([sys.executable, "-m", *command], cwd=ROOT, env=env, stdout=log,
                               stderr=subprocess.STDOUT, check=True, creationflags=flags)
            paths = list(metrics.glob(f"{condition}_2*.json"))
            if len(paths) != 1:
                raise RuntimeError(f"Expected exactly one output for {condition}, found {len(paths)}")
            verify_run(paths[0], condition, rows, dataset_hash)
            manifest["runs"][condition] = str(paths[0].resolve())
            write_json(manifest_path, manifest)
            print(f"Completed {condition}", flush=True)
        manifest.update(status="complete", completed_at=datetime.now(timezone.utc).isoformat())
        manifest.pop("active_condition", None)
    except BaseException as exc:
        manifest.update(status="interrupted", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        write_json(manifest_path, manifest)
        if proxy is not None:
            proxy.terminate()
            try:
                proxy.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proxy.kill()
                proxy.wait()
            proxy_log.close()
    print(f"Saved matched run manifest: {manifest_path}", flush=True)


if __name__ == "__main__":
    main()
