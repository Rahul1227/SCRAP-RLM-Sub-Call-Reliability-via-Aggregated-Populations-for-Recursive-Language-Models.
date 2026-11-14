"""Select a reproducible compact QA evaluation profile without changing credentials."""

import argparse
import json
from pathlib import Path

from dotenv import set_key

ROOT = Path(__file__).resolve().parents[1]


def profile(split: str) -> dict[str, str]:
    if split not in {"dev", "eval"}:
        raise ValueError("Split must be dev or eval.")
    return {
        "SNIAH_BENCHMARK_PATH": f"data/compact_qa_{split}.json",
        "MAX_EXAMPLES_PER_RUN": "0",
        "CONFIRM_LARGE_RUN": "yes",
        "MODEL_PROVIDER": "groq",
        "ALLOW_CROSS_PROVIDER_FALLBACK": "false",
        "MODEL_MAX_COMPLETION_TOKENS": "1000",
        "MODEL_MAX_INPUT_CHARACTERS": "16000",
        "POPULATION_SIZE": "3",
        "AGGREGATION_K": "2",
        "NUM_ROUNDS": "1",
        "AGGREGATION_OUTPUTS_PER_ROUND": "1",
        "AGGREGATION_TEMPERATURE": "0.7",
        "RLM_MAX_ITERATIONS": "4",
        "RESULTS_METRICS_DIR": f"results/metrics/compact_{split}",
        "RESULTS_LOG_DIR": f"results/logs/compact_{split}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "eval"), default="eval")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--show", action="store_true", help="Print public settings without changing the file")
    args = parser.parse_args()
    settings = profile(args.split)
    dataset = ROOT / settings["SNIAH_BENCHMARK_PATH"]
    if not dataset.is_file():
        parser.error("Compact data missing; run python -m src.compact_benchmark first.")
    if not args.show:
        for name, value in settings.items():
            set_key(str(args.env_file), name, value)
    print(json.dumps({"split": args.split, "applied": not args.show,
                      "settings": settings,
                      "note": "Credentials and model name are preserved. Restart the proxy after switching profiles. Full runs make paid API requests."}, indent=2))


if __name__ == "__main__":
    main()
