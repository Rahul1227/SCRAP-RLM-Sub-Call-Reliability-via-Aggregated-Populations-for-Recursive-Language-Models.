"""Generate the S-NIAH (single needle-in-a-haystack) benchmark subset.

Mirrors the RLM paper's S-NIAH task (a single fact hidden in a long, otherwise
irrelevant context, at a controllable depth) without depending on any
copyrighted source text -- the haystack is built from procedurally generated
filler sentences.

NOTE: this synthetic version was superseded by real_niah_generator.py once
testing showed RLM can solve a templated "the code is N" needle with a single
zero-cost Python regex inside its own REPL sandbox, regardless of haystack
size or hop count -- see README.md for the development history. Kept for
reference / comparison; not the active long-context benchmark.

Run once to (re)generate data/s_niah_subset.json:
    python -m src.niah_generator
"""

import json
import random
from pathlib import Path

from src import config
from src.filler_text import (
    DEPTHS,
    EXTRA_LONG_DEPTHS,
    GENERATION_SEED,
    TIERS,
    insert_needle,
    make_haystack,
)

TOPICS = [
    "greenhouse", "archive", "observatory", "workshop", "harbor", "orchard",
    "chapel", "foundry", "library annex", "weather station", "boathouse", "print shop",
]


def build_example(
    rng: random.Random,
    example_id: str,
    target_words: int,
    depth_fraction: float,
    topic: str,
) -> dict:
    code = rng.randint(100000, 999999)
    needle = (
        f"Buried in this passage is a fact worth remembering: the secret access "
        f"code for the {topic} is {code}."
    )
    question = f"What is the secret access code for the {topic}, according to the text?"
    sentences = make_haystack(rng, target_words)
    context = insert_needle(sentences, needle, depth_fraction)
    return {
        "id": example_id,
        "task_type": "long_context",
        "context": context,
        "question": question,
        "answer": str(code),
        "context_words": len(context.split()),
        "needle_depth_fraction": depth_fraction,
    }


def generate_examples() -> list[dict]:
    rng = random.Random(GENERATION_SEED)
    examples = []
    topic_index = 0

    for tier_name, target_words in TIERS:
        for depth in DEPTHS:
            topic = TOPICS[topic_index % len(TOPICS)]
            example_id = f"s_niah_{tier_name}_{int(depth * 100)}pct"
            examples.append(build_example(rng, example_id, target_words, depth, topic))
            topic_index += 1

    # A couple of extra long-tier examples for slightly more coverage at the
    # hardest tier.
    for depth in EXTRA_LONG_DEPTHS:
        topic = TOPICS[topic_index % len(TOPICS)]
        example_id = f"s_niah_long_{int(depth * 100)}pct"
        examples.append(build_example(rng, example_id, 8000, depth, topic))
        topic_index += 1

    return examples


def main() -> None:
    examples = generate_examples()
    output_path = Path(config.SNIAH_BENCHMARK_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(examples, file, indent=2)

    print(f"Wrote {len(examples)} S-NIAH examples to {output_path}")
    for example in examples:
        print(
            f"  {example['id']}: {example['context_words']} words, "
            f"depth {example['needle_depth_fraction']}, answer {example['answer']}"
        )


if __name__ == "__main__":
    main()
