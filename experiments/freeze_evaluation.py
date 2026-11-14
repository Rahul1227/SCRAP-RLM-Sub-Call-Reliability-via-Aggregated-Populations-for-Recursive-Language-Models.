"""Record the public method and file hashes before a live evaluation."""

import json
import hashlib
import sys
from datetime import datetime
from pathlib import Path

from experiments.run_combined import build_rlm_run_config
from src import config


def main() -> None:
    output = Path(config.RESULTS_METRICS_DIR) / "method_manifest.json"
    if output.exists():
        raise SystemExit(f"Already frozen: {output}. Preserve this record and use a new results directory for a new method.")
    files = [*Path("src").glob("*.py"), *Path("experiments").glob("*.py")]
    manifest = {
        "frozen_at": datetime.now().isoformat(), "python_version": sys.version,
        "method": build_rlm_run_config(), "max_examples_per_run": config.MAX_EXAMPLES_PER_RUN,
        "source_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)},
        "dataset_manifest_sha256": hashlib.sha256(Path("data/compact_qa_manifest.json").read_bytes()).hexdigest(),
        "evaluation_rule": "Run every selected example for all three conditions with this fixed method. Keep failures and all earlier development runs. No tuning or question selection based on evaluation outcomes.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Frozen method: {output}")


if __name__ == "__main__":
    main()
