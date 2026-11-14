"""Build a fixed, compact QA benchmark from the official SQuAD v1.1 corpus.

Generation uses no model responses and needs no API credentials. Paragraphs
remain complete; answer annotations stay outside the model-visible context.
"""

import argparse
import ast
import hashlib
import json
import math
import random
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SEED = 20261114
VERSION = "compact-squad-v1"
SOURCE_URL = "https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json"
MAX_CONTEXT_WORDS = 700
MAX_CONTEXT_BYTES = 4200
MAX_PARAGRAPH_WORDS = 180
MAX_PARAGRAPHS = 5


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def previous_titles(path: Path | None = None) -> set[str]:
    """Read the historical source list without importing its API configuration."""
    path = path or PROJECT_ROOT / "src/real_niah_generator.py"
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "REAL_QA_PAIRS"
            for target in node.targets
        ):
            return {row["title"] for row in ast.literal_eval(node.value)}
    raise ValueError("Could not find the historical REAL_QA_PAIRS source list.")


def compact_enough(text: str) -> bool:
    return len(text.split()) <= MAX_CONTEXT_WORDS and len(text.encode("utf-8")) <= MAX_CONTEXT_BYTES


def valid_answers(context: str, qa: dict) -> list[str]:
    answers = []
    for answer in qa.get("answers", []):
        text = answer.get("text", "")
        start = answer.get("answer_start", -1)
        if text and start >= 0 and context[start:start + len(text)] == text and text not in answers:
            answers.append(text)
    return answers


def select_articles(corpus: dict, excluded_titles: set[str], seed: int, total: int) -> list[dict]:
    eligible = []
    for article in corpus.get("data", []):
        if article["title"] in excluded_titles:
            continue
        for paragraph_index, paragraph in enumerate(article["paragraphs"]):
            context = paragraph["context"]
            if not 45 <= len(context.split()) <= MAX_PARAGRAPH_WORDS or not compact_enough(context):
                continue
            qa = next((qa for qa in paragraph.get("qas", []) if valid_answers(context, qa)), None)
            if qa is not None:
                eligible.append({"article": article, "paragraph_index": paragraph_index, "qa": qa})
                break
    if len(eligible) < total:
        raise ValueError(f"Need {total} distinct unused articles, found {len(eligible)}.")
    rng = random.Random(seed)
    rng.shuffle(eligible)
    return eligible[:total]


def relevance(question: str, passage: str) -> int:
    question_tokens = set(re.findall(r"[a-z0-9]+", question.casefold()))
    passage_tokens = set(re.findall(r"[a-z0-9]+", passage.casefold()))
    stopwords = {"a", "an", "the", "is", "was", "of", "in", "to", "what", "when", "where", "which", "how"}
    return len((question_tokens - stopwords) & passage_tokens)


def build_example(selected: dict, split: str, index: int, seed: int) -> dict:
    article = selected["article"]
    supporting_index = selected["paragraph_index"]
    qa = selected["qa"]
    support = article["paragraphs"][supporting_index]["context"]
    question = qa["question"].strip()
    aliases = valid_answers(support, qa)
    distractors = [
        (paragraph_index, paragraph["context"])
        for paragraph_index, paragraph in enumerate(article["paragraphs"])
        if paragraph_index != supporting_index
        and 35 <= len(paragraph["context"].split()) <= MAX_PARAGRAPH_WORDS
    ]
    distractors.sort(key=lambda item: (-relevance(question, item[1]), item[0]))
    passages = [(supporting_index, support)]
    for distractor in distractors:
        if len(passages) >= MAX_PARAGRAPHS:
            break
        trial = "\n\n".join(passage for _, passage in passages + [distractor])
        if compact_enough(trial):
            passages.append(distractor)
    # Shuffle complete passages using source identity, without looking at answers.
    rng = random.Random(f"{seed}:{qa['id']}")
    rng.shuffle(passages)
    context = "\n\n".join(passage for _, passage in passages)
    context_bytes = len(context.encode("utf-8"))
    return {
        "id": f"compact_{split}_{index:02d}",
        "task_type": "compact_qa",
        "benchmark_version": VERSION,
        "split": split,
        "context": context,
        "question": question,
        "answer": aliases[0],
        "answer_aliases": aliases,
        "source": "SQuAD v1.1 dev",
        "source_title": article["title"],
        "source_qa_id": qa["id"],
        "context_words": len(context.split()),
        "context_utf8_bytes": context_bytes,
        "estimated_context_tokens": math.ceil(context_bytes / 3),
        "context_token_estimator": "ceil(UTF-8 bytes / 3), heuristic, not model tokenizer",
        "source_paragraph_indices": [paragraph_index for paragraph_index, _ in passages],
        "supporting_source_paragraph_index": supporting_index,
        "supporting_context_sha256": sha256_bytes(support.encode("utf-8")),
        "context_sha256": sha256_bytes(context.encode("utf-8")),
    }


def generate_benchmark(corpus: dict, excluded_titles: set[str], seed: int = SEED,
                       dev_count: int = 3, eval_count: int = 12) -> tuple[list[dict], list[dict], dict]:
    if dev_count < 1 or eval_count < 1:
        raise ValueError("Development and evaluation counts must be positive.")
    selected = select_articles(corpus, excluded_titles, seed, dev_count + eval_count)
    development = [build_example(row, "dev", index, seed)
                   for index, row in enumerate(selected[:dev_count], start=1)]
    evaluation = [build_example(row, "eval", index, seed)
                  for index, row in enumerate(selected[dev_count:], start=1)]
    manifest = {
        "benchmark_version": VERSION, "seed": seed, "source_url": SOURCE_URL,
        "license": "CC BY-SA 4.0; source Wikipedia/SQuAD attribution retained in rows",
        "selection_rule": "Exclude previously evaluated titles; first eligible paragraph/QA per article; seeded article shuffle; first dev_count articles for development, next eval_count for evaluation.",
        "distractor_rule": "Up to four complete same-article paragraphs ranked by question-token overlap then original paragraph index, admitted only while within context budget; seeded paragraph shuffle.",
        "max_context_words": MAX_CONTEXT_WORDS, "max_context_utf8_bytes": MAX_CONTEXT_BYTES,
        "estimated_context_tokens_max": max(row["estimated_context_tokens"] for row in development + evaluation),
        "token_budget_note": "Context token counts are heuristic. Full request includes instructions, completion allowance and synthesis candidates; preflight the same model/limits for every condition.",
        "excluded_prior_titles": sorted(excluded_titles),
        "development": [{"id": row["id"], "source_title": row["source_title"], "source_qa_id": row["source_qa_id"], "context_sha256": row["context_sha256"]} for row in development],
        "evaluation": [{"id": row["id"], "source_title": row["source_title"], "source_qa_id": row["source_qa_id"], "context_sha256": row["context_sha256"]} for row in evaluation],
        "evaluation_policy": "Freeze this manifest before any model runs. Develop using development only; report every evaluation example, including failures. No output-based selection or resampling. Article-disjoint development/evaluation and all prior eleven article titles excluded; public SQuAD may exist in model pretraining.",
    }
    return development, evaluation, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=PROJECT_ROOT / "data/squad_dev_v1.1.json")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "data")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--dev-count", type=int, default=3)
    parser.add_argument("--eval-count", type=int, default=12)
    args = parser.parse_args()
    try:
        source_bytes = args.source.read_bytes()
        development, evaluation, manifest = generate_benchmark(
            json.loads(source_bytes), previous_titles(), args.seed, args.dev_count, args.eval_count
        )
        manifest["source_sha256"] = sha256_bytes(source_bytes)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for filename, content in (("compact_qa_dev.json", development), ("compact_qa_eval.json", evaluation),
                                  ("compact_qa_manifest.json", manifest)):
            (args.output_dir / filename).write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Could not generate compact benchmark: {exc}\n")
    print(f"Wrote {len(development)} development and {len(evaluation)} evaluation examples to {args.output_dir}")
    print(f"Maximum context: {max(row['context_words'] for row in development + evaluation)} words; "
          f"{max(row['context_utf8_bytes'] for row in development + evaluation)} UTF-8 bytes.")


if __name__ == "__main__":
    main()
