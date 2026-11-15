"""Small, deterministic retrieval tasks inspired by NIAH and RULER.

These are locally generated compact adaptations, not the official benchmark
instances or long-context scores. Only ``context`` and ``question`` are model
inputs; gold answers and construction metadata belong to evaluation code.
Generation is offline and does not import API configuration.
"""

import hashlib
import random


VERSION = "compact-retrieval-v1"
MAX_CONTEXT_BYTES = 3000
DEPTHS = (0.1, 0.5, 0.9)
EVALUATION_WORDS = (160, 360)
SOURCES = {
    "single_needle": "https://github.com/gkamradt/needle-in-a-haystack",
    "multi_needle": "https://github.com/NVIDIA/RULER",
}


def _example(family: str, split: str, words: int, depth: float,
             replicate: int, seed: int) -> dict:
    identity = f"{seed}:{family}:{split}:{words}:{depth}:{replicate}"
    example_seed = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:8], "big")
    rng = random.Random(example_seed)
    # Every complete record has ten words. Even the largest setting is safely
    # below the byte cap, without cutting a record or dropping evidence.
    count = words // 10
    lower, upper = (100000, 500000) if split == "dev" else (500000, 900000)
    keys = [f"K{number}" for number in rng.sample(range(lower, upper), count)]
    values = [f"V{number}" for number in rng.sample(range(lower, upper), count)]
    records = [
        f"Parcel {key} has seal {value} and a clear inspection record."
        for key, value in zip(keys, values)
    ]
    anchor = min(count - 1, round(depth * count))
    indices = [anchor]
    if family == "multi_needle":
        # Three separated facts must be retrieved. The requested order is
        # independently shuffled, so copying a document-order span cannot pass.
        indices += [(anchor + count // 3) % count,
                    (anchor + 2 * count // 3) % count]
        rng.shuffle(indices)
    query_keys = [keys[index] for index in indices]
    if family == "single_needle":
        question = (f"What is the seal of parcel {query_keys[0]}? "
                    "Return only the seal identifier.")
    else:
        question = (f"What are the seals of parcels {', '.join(query_keys)}, "
                    "in exactly that order? Return only the three seal identifiers "
                    "separated by commas.")
    answer = ", ".join(values[index] for index in indices)
    context = "\n".join(records)
    context_bytes = len(context.encode("utf-8"))
    if context_bytes > MAX_CONTEXT_BYTES:
        raise ValueError("Complete-record context exceeds the retrieval byte budget.")
    return {
        "id": f"{family}_{split}_w{words}_d{round(depth * 100):02d}_r{replicate:03d}",
        "benchmark_version": VERSION,
        "task_type": family,
        "dataset_family": family,
        "split": split,
        "context": context,
        "question": question,
        "answer": answer,
        "answer_aliases": [answer],
        "context_words": len(context.split()),
        "context_utf8_bytes": context_bytes,
        "depth_fraction": depth,
        "nominal_context_words": words,
        "measured_depth_fraction": anchor / count,
        "support_depth_fractions": [index / count for index in indices],
        "difficulty": "single-key retrieval" if family == "single_needle" else "three-key ordered retrieval",
        "source": SOURCES[family],
        "source_note": "Locally generated compact adaptation; not official benchmark instances or scores.",
        "generation_seed": seed,
        "example_seed": example_seed,
        "replicate": replicate,
        "queried_keys": query_keys,
        "needle_record_indices": indices,
        "record_count": count,
        "context_sha256": hashlib.sha256(context.encode("utf-8")).hexdigest(),
    }


def generate_retrieval_benchmarks(seed: int = 20261115, repeats: int = 1) -> dict[str, dict[str, list[dict]]]:
    """Return two families, each with disjoint development/evaluation items.

    Evaluation has two context sizes x three anchor depths x ``repeats``
    independent instances. Development has three 240-word instances. Replicate
    identities are stable: increasing repeats never changes earlier instances.
    ``depth_fraction`` is the requested anchor depth; measured depths are also
    retained because complete-record boundaries quantize placement.
    """
    if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    result = {}
    for family in SOURCES:
        result[family] = {
            "dev": [_example(family, "dev", 240, depth, 0, seed) for depth in DEPTHS],
            "eval": [_example(family, "eval", words, depth, replicate, seed)
                     for replicate in range(repeats)
                     for words in EVALUATION_WORDS for depth in DEPTHS],
        }
    return result
