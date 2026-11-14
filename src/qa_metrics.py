"""Gold-blind answer extraction with SQuAD-style multi-reference QA metrics."""

import re
import string
from collections import Counter
from collections.abc import Sequence

from src.scoring import extract_boxed_answer, extract_labeled_answer

SCORING_VERSION = "qa-alias-exact-f1-v1"


def normalize_qa_answer(text: str) -> str:
    text = "".join(char for char in text.lower() if char not in string.punctuation)
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", text).split())


def score_strict_qa(prediction: str, references: Sequence[str]) -> dict:
    if not references or not all(isinstance(answer, str) and answer.strip() for answer in references):
        raise ValueError("QA scoring requires nonempty reference answers.")
    text = prediction.strip()
    invalid = not text or "```" in text or text.startswith(("Error:", "[ERROR:"))
    extracted = "" if invalid else (extract_boxed_answer(text) or extract_labeled_answer(text) or text)
    actual = normalize_qa_answer(extracted)
    exact = False
    best_f1 = 0.0
    for reference in references:
        expected = normalize_qa_answer(reference)
        exact |= bool(actual) and actual == expected
        actual_tokens, expected_tokens = actual.split(), expected.split()
        shared = sum((Counter(actual_tokens) & Counter(expected_tokens)).values())
        total = len(actual_tokens) + len(expected_tokens)
        best_f1 = max(best_f1, 2 * shared / total if total else 0.0)
    return {"strict_correct": exact, "token_f1": best_f1,
            "strict_extracted_answer": extracted, "scoring_version": SCORING_VERSION}
