import importlib.util
import re
import string
from pathlib import Path
from typing import Any, Optional


def score_answer(prediction: str, ground_truth: str) -> dict[str, Any]:
    expected = normalize_answer(ground_truth)
    if normalize_answer(prediction) == expected:
        return {
            "extracted_answer": prediction.strip(),
            "correct": True,
            "extraction_failed": False,
            "match_type": "exact",
        }

    extracted = extract_answer(prediction, ground_truth)
    actual = normalize_answer(extracted)

    match_type = "none"
    correct = bool(actual) and actual == expected
    if correct:
        match_type = "exact"
    if not correct:
        correct = numbers_match(actual, expected)
        if correct:
            match_type = "numeric"
    if not correct:
        correct = rsa_math_match(extracted, ground_truth)
        if correct:
            match_type = "math_equivalent"
    if not correct and contains_as_phrase(actual, expected):
        # Credits an answer that states the gold phrase exactly but wraps it
        # in extra, still-correct words -- e.g. "1 August 1944" against a gold
        # answer of "August 1944", or "outside linebacker" against
        # "linebacker". Plain SQuAD exact-match has no way to credit this; the
        # official SQuAD metric pairs EM with token-F1 for exactly this reason.
        # This does not change what counts as extraction failure -- only
        # whether a successfully extracted, verbose-but-correct answer counts.
        correct = True
        match_type = "contains"

    return {
        "extracted_answer": extracted,
        "correct": correct,
        "extraction_failed": not bool(actual),
        "match_type": match_type,
    }


def extract_answer(text: str, ground_truth: str) -> str:
    boxed = extract_boxed_answer(text)
    if boxed:
        return boxed

    labeled = extract_labeled_answer(text)
    if labeled:
        return labeled

    number = extract_last_number(text)
    if number and is_single_number(ground_truth):
        return number

    return text.strip()


def extract_answer_for_voting(text: str) -> str:
    """Ground-truth-blind extraction, for use inside the aggregator while it's
    voting on candidates -- it must never see the correct answer, so this
    can't gate the numeric fallback on is_single_number(ground_truth) the way
    extract_answer() does. Falls back to the last number in the text
    unconditionally, then the full text as a last resort."""
    boxed = extract_boxed_answer(text)
    if boxed:
        return boxed

    labeled = extract_labeled_answer(text)
    if labeled:
        return labeled

    number = extract_last_number(text)
    if number:
        return number

    return text.strip()


def extract_boxed_answer(text: str) -> Optional[str]:
    match = re.search(r"\\boxed\{([^{}]+)\}", text)
    if match:
        return match.group(1).strip()
    return None


def extract_labeled_answer(text: str) -> Optional[str]:
    # Prefer the LAST labeled match, not the first: models often print a bold
    # header like "**Final answer:**" followed by the real value on the next
    # line (or after a self-correction), so the first match can be an empty or
    # markdown-only fragment. Clean each candidate before accepting it.
    matches = re.findall(r"(?:final answer|answer)\s*:\s*(.+)", text, re.IGNORECASE)
    for candidate in reversed(matches):
        cleaned = clean_extracted_text(candidate)
        if cleaned:
            return cleaned
    return None


def clean_extracted_text(text: str) -> str:
    """Strips markdown emphasis/code markers and trailing punctuation that
    models commonly wrap answers in, e.g. "**70**", "`70`", "** 16."."""
    cleaned = text.strip().strip("*`_").strip().rstrip(".").strip("*`_")
    return cleaned.strip()


def extract_last_number(text: str) -> Optional[str]:
    matches = re.findall(r"-?\d+(?:\.\d+)?", text)
    if matches:
        return matches[-1]
    return None


def normalize_answer(text: str) -> str:
    """Matches the official SQuAD evaluation's normalization (Rajpurkar et al.
    2016): lowercase, drop articles, strip punctuation, collapse whitespace.
    Needed now that the long-context benchmark uses real SQuAD-style answers
    like "Denver Broncos", where "the Denver Broncos" must still match.
    Keeps decimal points so numeric answers like "3.14" aren't mangled into
    "314" -- only a trailing sentence-ending period is dropped."""
    text = text.lower().strip()
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    punctuation_to_strip = string.punctuation.replace(".", "")
    text = "".join(ch for ch in text if ch not in punctuation_to_strip)
    text = text.rstrip(".")
    return " ".join(text.split())


def contains_as_phrase(haystack: str, needle: str) -> bool:
    """Word-boundary substring check, both sides already normalize_answer()'d.
    Guarded against spurious matches: skipped for gold answers under 3
    characters or purely numeric (where accidental containment is likely and
    numbers_match already handles the numeric case exactly)."""
    if not needle or len(needle) < 3 or is_single_number(needle):
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack) is not None


def numbers_match(prediction: str, ground_truth: str) -> bool:
    try:
        return float(prediction) == float(ground_truth)
    except ValueError:
        return False


def is_single_number(text: str) -> bool:
    return bool(re.fullmatch(r"\s*-?\d+(?:\.\d+)?\s*", text))


def rsa_math_match(prediction: str, ground_truth: str) -> bool:
    rsa_math = load_rsa_math_module()
    if rsa_math is None:
        return False
    return bool(rsa_math.is_equiv(prediction, ground_truth))


def load_rsa_math_module() -> Optional[Any]:
    math_path = Path(__file__).resolve().parents[1] / "RSA" / "rewards" / "math.py"
    if not math_path.exists():
        return None

    spec = importlib.util.spec_from_file_location("rsa_rewards_math", math_path)
    if spec is None or spec.loader is None:
        return None

    try:
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except ImportError:
        return None
