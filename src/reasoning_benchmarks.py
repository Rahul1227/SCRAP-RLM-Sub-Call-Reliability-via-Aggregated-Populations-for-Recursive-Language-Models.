"""Compact, locally generated adaptations of RULER reasoning task ideas.

These are original synthetic examples inspired by variable tracking and
aggregation in https://github.com/NVIDIA/RULER and the bAbI task collection
(https://research.facebook.com/downloads/babi/). They are not official benchmark
examples, implementations, or scores. No model or credentials are used.
"""

from __future__ import annotations

import hashlib
import random

MAX_CONTEXT_BYTES = 3000
DEPTHS = (0.1, 0.5, 0.9)
SOURCE = "https://github.com/NVIDIA/RULER"
VERSION = "compact-reasoning-v1"
_FILLER = (
    "The staff sort each box and log its place daily.",
    "Old maps show the main road past the stone wall.",
    "A small group checks the gate at the close of day.",
    "The west wing has a plain desk near each door.",
    "Each shelf has room for books and a few blank forms.",
)


def _rng(seed: int, identity: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{identity}".encode()).digest()
    return random.Random(int.from_bytes(digest, "big"))


def _filler(rng: random.Random, words: int) -> list[str]:
    tokens: list[str] = []
    while len(tokens) < words:
        tokens.extend(rng.choice(_FILLER).split())
    return tokens[:words]


def _place_block(
    rng: random.Random, block: list[str], target_words: int, depth: float,
) -> tuple[str, float]:
    """Place intact records among filler; depth operates on available filler.

    Actual block-start depth is separately measured in context words. Requested
    depth is not a claim that a multi-record block starts at 90% of all words.
    """
    block_words = sum(len(line.split()) for line in block)
    filler = _filler(rng, target_words - block_words)
    at = round(len(filler) * depth)
    pieces = [" ".join(filler[:at]), *block, " ".join(filler[at:])]
    context = "\n".join(piece for piece in pieces if piece)
    return context, at / len(context.split())


def _base(
    family: str, split: str, index: int, seed: int, words: int, depth: float,
    context: str, question: str, answer: str, difficulty: str, actual_depth: float,
) -> dict:
    if len(context.encode("utf-8")) > MAX_CONTEXT_BYTES:
        raise ValueError("Generated reasoning context exceeds the UTF-8 byte budget")
    return {
        "id": f"{family}_{split}_{index:04d}",
        "task_type": "long_context",
        "dataset_family": family,
        "split": split,
        "context": context,
        "question": question,
        "answer": answer,
        "answer_aliases": [answer],
        "context_words": len(context.split()),
        "context_utf8_bytes": len(context.encode("utf-8")),
        "depth_fraction": depth,
        "nominal_context_words": words,
        "actual_depth_fraction": actual_depth,
        "depth_definition": "Requested block placement among available filler words; actual_depth_fraction measures the first block word in the complete context.",
        "difficulty": difficulty,
        "source": SOURCE,
        "benchmark_adaptation": VERSION,
        "generation_seed": seed,
    }


def _tracking(split: str, index: int, seed: int, words: int, depth: float) -> dict:
    rng = _rng(seed, f"variable_tracking:{split}:{index}:{words}:{depth}")
    namespace = f"{'D' if split == 'dev' else 'E'}{index:03d}"
    # Keep each task identical in structural difficulty across context lengths.
    hops = {0.1: 2, 0.5: 3, 0.9: 4}[depth]
    variables = [f"V{namespace}{letter}" for letter in "abcde"[:hops + 1]]
    alphabet = "abcdefghjkmnpqrstuvwxyz"
    answer = "tag_" + "".join(rng.choice(alphabet) for _ in range(9))
    definitions = [f"{left} equals {right}." for left, right in zip(variables, variables[1:])]
    definitions.append(f"{variables[-1]} equals {answer}.")
    # Each distractor has its own left-hand side and terminates separately.
    for letter in "xyz":
        token = "tag_" + "".join(rng.choice(alphabet) for _ in range(9))
        definitions.append(f"V{namespace}{letter} equals {token}.")
    rng.shuffle(definitions)
    block = ["Each equality below is static and independent of statement order.", *definitions]
    context, actual = _place_block(rng, block, words, depth)
    question = (
        f"Following the static equalities, what terminal tag does {variables[0]} equal? "
        "Return only that tag."
    )
    row = _base("variable_tracking", split, index, seed, words, depth, context,
                question, answer, f"{hops}_hops", actual)
    row.update({"tracking_start": variables[0], "tracking_hops": hops,
                "tracking_variables": variables, "support_statements": [
                    line for line in definitions if line.split()[0] in variables],
                "oracle_type": "parse_static_equalities"})
    return row


def _aggregation(split: str, index: int, seed: int, words: int, depth: float) -> dict:
    rng = _rng(seed, f"aggregation:{split}:{index}:{words}:{depth}")
    namespace = f"{'D' if split == 'dev' else 'E'}{index:03d}"
    zones = ("north", "south", "east", "west")
    states = ("open", "closed")
    query_zone, query_state = rng.choice(zones), rng.choice(states)
    count = 16
    records = []
    # Balanced matching and near-matching records make both filters necessary.
    for number in range(count):
        if number % 4 == 0:
            zone, state = query_zone, query_state
        elif number % 4 == 1:
            zone = query_zone
            state = next(value for value in states if value != query_state)
        elif number % 4 == 2:
            zone = rng.choice([value for value in zones if value != query_zone])
            state = query_state
        else:
            zone, state = rng.choice(zones), rng.choice(states)
        records.append({"record_id": f"R{namespace}{number:02d}", "zone": zone,
                        "state": state, "units": rng.randint(2, 19)})
    rng.shuffle(records)
    block = ["The table columns are record, zone, state, units."] + [
        f"{record['record_id']} {record['zone']} {record['state']} {record['units']}"
        for record in records
    ]
    context, actual = _place_block(rng, block, words, depth)
    matches = [record for record in records if record["zone"] == query_zone
               and record["state"] == query_state]
    operation = "sum" if depth == 0.5 else "count"
    if operation == "count":
        question = (f"How many table records have zone {query_zone} AND state {query_state}? "
                    "Return only the integer count.")
        answer = str(len(matches))
    else:
        question = (f"What is the total units for table records with zone {query_zone} "
                    f"AND state {query_state}? Return only the integer total.")
        answer = str(sum(record["units"] for record in matches))
    row = _base("aggregation", split, index, seed, words, depth, context,
                question, answer, f"{operation}_{count}_records", actual)
    row.update({"aggregation_operation": operation, "query_zone": query_zone,
                "query_state": query_state, "records": records,
                "matching_record_ids": [record["record_id"] for record in matches],
                "evidence_extent_words": sum(len(line.split()) for line in block),
                "oracle_type": "parse_filtered_table"})
    return row


def generate_reasoning_benchmarks(seed: int = 20261115, repeats: int = 1) -> dict:
    """Return two families, each containing three dev and 6*repeats eval rows.

    Repeats generate independent items rather than duplicate the same context.
    The 10/50/90-percent placements use two/three/four tracking links and
    count/sum/count aggregation over 16 records. Structural difficulty is held
    fixed across the two context lengths. Difficulty and placement are coupled,
    so placement-only causal effects cannot be inferred from this small design.
    """
    if isinstance(repeats, bool) or not isinstance(repeats, int) or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    result = {}
    for family, builder in (("variable_tracking", _tracking), ("aggregation", _aggregation)):
        development = [builder("dev", index, seed, 240, depth)
                       for index, depth in enumerate(DEPTHS)]
        evaluation = []
        for _ in range(repeats):
            for words in (160, 360):
                for depth in DEPTHS:
                    evaluation.append(builder("eval", len(evaluation), seed, words, depth))
        result[family] = {"dev": development, "eval": evaluation}
    return result
