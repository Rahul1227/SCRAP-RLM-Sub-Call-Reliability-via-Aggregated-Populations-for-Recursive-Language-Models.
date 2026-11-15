"""Freeze a compact, five-family benchmark without any model requests.

Synthetic tasks are adaptations of NIAH/RULER rather than official instances.
The natural-text task uses previously unused official SQuAD articles.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "compact-multibench-v1"
SEED = 20261115
MAX_CONTEXT_BYTES = 3000
PROFILE = {
    "MODEL_PROVIDER": "groq", "GROQ_MODEL_NAME": "openai/gpt-oss-120b",
    "GROQ_REASONING_EFFORT": "low", "ALLOW_CROSS_PROVIDER_FALLBACK": "false",
    "MODEL_MAX_COMPLETION_TOKENS": "1000", "MODEL_MAX_INPUT_CHARACTERS": "16000",
    "MODEL_MAX_REQUEST_TOKEN_BOUND": "7600", "POPULATION_SIZE": "3",
    "AGGREGATION_K": "2", "NUM_ROUNDS": "1", "AGGREGATION_OUTPUTS_PER_ROUND": "1",
    "AGGREGATION_TEMPERATURE": "0.7", "AGGREGATION_SEED": "7",
    "CONSENSUS_GUARD_MIN_VOTES": "2", "NIM_MAX_CONCURRENCY": "1",
    "NIM_MIN_REQUEST_INTERVAL_SECONDS": "8", "NIM_MAX_RETRIES": "3",
    "RLM_MAX_ITERATIONS": "6", "RLM_MAX_DEPTH": "2", "RLM_MAX_CONCURRENT_SUBCALLS": "1",
    "CONFIRM_LARGE_RUN": "yes", "MAX_EXAMPLES_PER_RUN": "0",
}


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def excluded_source_titles() -> set[str]:
    from src.compact_benchmark import previous_titles
    titles = previous_titles()
    for name in ("compact_qa_dev.json", "compact_qa_eval.json"):
        path = ROOT / "data" / name
        if path.exists():
            titles.update(row["source_title"] for row in json.loads(path.read_text(encoding="utf-8")))
    return titles


def validate_splits(development: list[dict], evaluation: list[dict]) -> None:
    identifiers = set()
    hashes = set()
    for split, rows in (("dev", development), ("eval", evaluation)):
        if not rows:
            raise ValueError(f"Empty {split} split")
        for row in rows:
            if row["id"] in identifiers:
                raise ValueError(f"Duplicate example ID: {row['id']}")
            identifiers.add(row["id"])
            context_bytes = row["context"].encode("utf-8")
            context_hash = digest(context_bytes)
            if context_hash in hashes:
                raise ValueError("Duplicate context across benchmark items")
            hashes.add(context_hash)
            if row["split"] != split or not row["answer_aliases"] or row["answer"] not in row["answer_aliases"]:
                raise ValueError("Invalid split or answer annotations")
            if len(context_bytes) > MAX_CONTEXT_BYTES:
                raise ValueError(f"Context over budget: {row['id']}")
            if row["context_words"] != len(row["context"].split()) or row["context_utf8_bytes"] != len(context_bytes):
                raise ValueError("Incorrect context length metadata")
            row["context_sha256"] = context_hash
    dev_titles = {r["source_title"] for r in development if "source_title" in r}
    eval_titles = {r["source_title"] for r in evaluation if "source_title" in r}
    if dev_titles & eval_titles:
        raise ValueError("Natural-text article leakage between splits")


def generate_suite(corpus: dict, excluded_titles: set[str], seed: int = SEED,
                   repeats: int = 1) -> tuple[list[dict], list[dict], dict]:
    from src.retrieval_benchmarks import generate_retrieval_benchmarks
    from src.reasoning_benchmarks import generate_reasoning_benchmarks
    from src.real_qa_benchmark import generate_real_qa_benchmark

    families = {**generate_retrieval_benchmarks(seed, repeats),
                **generate_reasoning_benchmarks(seed, repeats),
                "real_qa": generate_real_qa_benchmark(corpus, excluded_titles, seed, repeats)}
    development, evaluation = [], []
    for family, splits in families.items():
        for split, target in (("dev", development), ("eval", evaluation)):
            for row in splits[split]:
                row["dataset_family"] = family
                row["suite_version"] = VERSION
                target.append(row)
    validate_splits(development, evaluation)
    manifest = {
        "version": VERSION, "seed": seed, "repeats": repeats,
        "family_counts": {name: {split: len(rows) for split, rows in splits.items()}
                          for name, splits in families.items()},
        "max_context_utf8_bytes": max(r["context_utf8_bytes"] for r in development + evaluation),
        "excluded_prior_squad_titles": sorted(excluded_titles),
        "evaluation_design": "Five families; each has two nominal lengths (160/360 words) x three nominal evidence depths (10/50/90 percent) x independently generated repeats. Natural paragraphs remain complete, so actual lengths/depths differ. Aggregation and multi-needle evidence spans multiple positions.",
        "evaluation_policy": "Freeze before evaluation; use development for engineering only. Retain every evaluation item and failure. No output-based item selection, prompt tuning or result replacement. A single stochastic matched run is exploratory; official benchmark or long-context performance is not claimed.",
        "token_policy": "3000-byte context cap; every actual upstream request checked using UTF-8 content bytes +64 framing per message +1000 reserved output <=7600. This is a conservative bound, not an exact tokenizer count. No truncation. Serial requests, 8-second client pacing, provider retry-after and existing same-model account fallback. Organization limits are shared; account limits may differ.",
        "published_groq_free_limits": {"source": "https://console.groq.com/docs/rate-limits",
            "checked_on": "2026-11-15", "rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000},
        "planned_minimum_calls_evaluation": len(evaluation) * 11,
        "profile": PROFILE,
        "sources": ["https://github.com/gkamradt/needle-in-a-haystack", "https://github.com/NVIDIA/RULER",
                    "https://rajpurkar.github.io/SQuAD-explorer/"],
    }
    return development, evaluation, manifest


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/squad_dev_v1.1.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    source_bytes = args.source.read_bytes()
    dev, evaluation, manifest = generate_suite(json.loads(source_bytes), excluded_source_titles(), args.seed, args.repeats)
    manifest["source_sha256"] = digest(source_bytes)
    for split, rows in (("dev", dev), ("eval", evaluation)):
        path = args.output_dir / f"multibench_{split}.json"
        write_json(path, rows)
        manifest[f"{split}_sha256"] = digest(path.read_bytes())
        for family in sorted({row["dataset_family"] for row in rows}):
            write_json(args.output_dir / "multibench" / f"{family}_{split}.json",
                       [row for row in rows if row["dataset_family"] == family])
    smoke = [next(row for row in dev if row["dataset_family"] == family and row["depth_fraction"] == 0.5)
             for family in sorted({row["dataset_family"] for row in dev})]
    smoke_path = args.output_dir / "multibench_smoke.json"
    write_json(smoke_path, smoke)
    manifest["smoke_sha256"] = digest(smoke_path.read_bytes())
    write_json(args.output_dir / "multibench_manifest.json", manifest)
    print(json.dumps({"dev": len(dev), "eval": len(evaluation), "families": dict(Counter(r["dataset_family"] for r in evaluation)),
                      "max_context_bytes": manifest["max_context_utf8_bytes"], "minimum_evaluation_calls": len(evaluation) * 11}, indent=2))


if __name__ == "__main__":
    main()
