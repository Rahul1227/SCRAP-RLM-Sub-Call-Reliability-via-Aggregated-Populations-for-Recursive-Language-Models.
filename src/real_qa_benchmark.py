"""Build new article-disjoint compact SQuAD reading-comprehension items.

All source paragraphs remain complete. This is a compact SQuAD adaptation,
not an official SQuAD leaderboard evaluation. Gold labels and provenance stay
outside the model-visible context/question. Generation uses no model or API.
"""

import hashlib
import random

from src.compact_benchmark import relevance, valid_answers


VERSION = "compact-real-qa-v1"
SOURCE_URL = "https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json"
MAX_CONTEXT_BYTES = 3000
DEPTHS = (0.1, 0.5, 0.9)


def _eligible_articles(corpus: dict, excluded_titles: set[str]) -> list[dict]:
    candidates = []
    seen_titles = set(excluded_titles)
    for article in corpus.get("data", []):
        title = article["title"]
        if title in seen_titles:
            continue
        seen_titles.add(title)
        paragraphs = article.get("paragraphs", [])
        compact = [(index, paragraph) for index, paragraph in enumerate(paragraphs)
                   if 25 <= len(paragraph["context"].split()) <= 100]
        if len(compact) < 5 or sum(len(p["context"].split()) for _, p in compact) < 360:
            continue
        selected = None
        for index, paragraph in compact:
            if len(paragraph["context"].split()) < 45:
                continue
            qa = next((qa for qa in paragraph.get("qas", [])
                       if valid_answers(paragraph["context"], qa)), None)
            if qa is not None:
                selected = {"article": article, "paragraph_index": index, "qa": qa,
                            "compact_paragraphs": compact}
                break
        if selected is not None:
            candidates.append(selected)
    return candidates


def _build_example(selected: dict, split: str, target: int, depth: float,
                   replicate: int, seed: int) -> dict:
    article, qa = selected["article"], selected["qa"]
    source_index = selected["paragraph_index"]
    support = article["paragraphs"][source_index]["context"]
    question = qa["question"].strip()
    identity = f"{seed}:{split}:{target}:{depth}:{replicate}:{qa['id']}"
    example_seed = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:8], "big")
    rng = random.Random(example_seed)
    distractors = [(index, paragraph["context"])
                  for index, paragraph in selected["compact_paragraphs"] if index != source_index]
    distractors.sort(key=lambda pair: (-relevance(question, pair[1]), pair[0]))
    passages = [(source_index, support)]
    current_words = len(support.split())
    # Context selection uses only question/passage text and budgets. It never
    # searches gold aliases or rejects distractors because they contain a gold.
    for distractor in distractors:
        trial_words = current_words + len(distractor[1].split())
        trial_context = "\n\n".join(text for _, text in passages + [distractor])
        if (abs(trial_words - target) < abs(current_words - target)
                and len(trial_context.encode("utf-8")) <= MAX_CONTEXT_BYTES):
            passages.append(distractor)
            current_words = trial_words
    remaining = passages[1:]
    rng.shuffle(remaining)
    total_words = current_words
    offsets = [sum(len(text.split()) for _, text in remaining[:index])
               for index in range(len(remaining) + 1)]
    insertion_index = min(range(len(offsets)), key=lambda index: abs(offsets[index] / total_words - depth))
    passages = remaining[:insertion_index] + [(source_index, support)] + remaining[insertion_index:]
    context = "\n\n".join(text for _, text in passages)
    aliases = valid_answers(support, qa)
    context_bytes = len(context.encode("utf-8"))
    if context_bytes > MAX_CONTEXT_BYTES:
        raise ValueError("Complete-paragraph context exceeds the QA byte budget.")
    return {
        "id": f"real_qa_{split}_w{target}_d{round(depth * 100):02d}_r{replicate:03d}",
        "task_type": "real_qa", "dataset_family": "real_qa", "split": split,
        "benchmark_version": VERSION,
        "context": context, "question": question,
        "answer": aliases[0], "answer_aliases": aliases,
        "context_words": len(context.split()), "context_utf8_bytes": context_bytes,
        "depth_fraction": depth, "nominal_context_words": target,
        "measured_depth_fraction": offsets[insertion_index] / total_words,
        "support_depth_fractions": [offsets[insertion_index] / total_words],
        "depth_note": "Support start at nearest complete-paragraph boundary; requested and measured depths can differ.",
        "difficulty": "extractive reading comprehension with same-article distractors",
        "source": SOURCE_URL, "source_title": article["title"], "source_qa_id": qa["id"],
        "license": "CC BY-SA 4.0; SQuAD v1.1 and source Wikipedia article attribution.",
        "source_note": "Locally constructed compact adaptation, not official SQuAD benchmark scores.",
        "source_article_url": "https://en.wikipedia.org/wiki/" + article["title"],
        "generation_seed": seed, "example_seed": example_seed, "replicate": replicate,
        "source_paragraph_indices": [index for index, _ in passages],
        "supporting_source_paragraph_index": source_index,
        "supporting_passage": support,
        "supporting_context_sha256": hashlib.sha256(support.encode("utf-8")).hexdigest(),
        "context_sha256": hashlib.sha256(context.encode("utf-8")).hexdigest(),
        "source_answer_annotations": [dict(answer) for answer in qa["answers"]
                                      if answer.get("text") in aliases
                                      and support[answer["answer_start"]:answer["answer_start"] + len(answer["text"])] == answer["text"]],
    }


def generate_real_qa_benchmark(corpus: dict, excluded_titles: set[str],
                               seed: int = 20261115, repeats: int = 1) -> dict[str, list[dict]]:
    """Return dev3/eval(6 x repeats) items, each from a distinct new article.

    Caller supplies all previously used article titles in ``excluded_titles``.
    More repeats require additional unused eligible articles, and fail clearly
    when the retained source corpus cannot provide them. Source selection and
    contexts never depend on model outputs.
    """
    if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    candidates = _eligible_articles(corpus, excluded_titles)
    required = 3 + 6 * repeats
    if len(candidates) < required:
        raise ValueError(f"Need {required} distinct unused eligible articles; found {len(candidates)}.")
    random.Random(seed).shuffle(candidates)
    dev = [_build_example(selected, "dev", 240, depth, 0, seed)
           for selected, depth in zip(candidates[:3], DEPTHS)]
    settings = [(words, depth, replicate) for replicate in range(repeats)
                for words in (160, 360) for depth in DEPTHS]
    evaluation = [_build_example(selected, "eval", words, depth, replicate, seed)
                  for selected, (words, depth, replicate) in zip(candidates[3:], settings)]
    return {"dev": dev, "eval": evaluation}
