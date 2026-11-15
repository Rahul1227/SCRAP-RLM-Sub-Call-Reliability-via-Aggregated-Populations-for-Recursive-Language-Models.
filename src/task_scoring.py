"""Prospective task-specific scoring; historical primary metrics stay unchanged.

Freeze this version and each item's explicit answer_type before new inference.
Numeric answers are exact Decimal values with no tolerance, units, grouping
commas, exponent notation, or sentence punctuation. Integer syntax allows only
an optional sign and digits. Decimal syntax also allows a fractional part.
Identifiers are opaque, case-sensitive single tokens; lists use ASCII commas,
preserve order and cardinality, and allow whitespace around each token.
"""

from collections.abc import Sequence
from decimal import Decimal
import re

from src.qa_metrics import score_strict_qa

SCORING_VERSION = "task-specific-exact-v1"
ANSWER_TYPES = frozenset({"qa", "identifier", "ordered_identifiers", "integer", "decimal"})
_INTEGER = re.compile(r"[+-]?[0-9]+")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
_IDENTIFIER = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def _whole_answer(text: str) -> str:
    """Accept only a bare answer or an entire wrapper, without prose search.

    Deliberately avoid the legacy punctuation cleaner: it can remove part of an
    identifier or silently turn sentence punctuation into numeric syntax.
    """
    text = text.strip()
    if not text or "```" in text or text.startswith(("Error:", "[ERROR:")):
        return ""
    boxed = re.fullmatch(r"(?P<dollar>\$?)\\boxed\{(?P<answer>[^{}]+)\}(?P=dollar)", text)
    if boxed:
        return boxed.group("answer").strip()
    labeled = re.fullmatch(r"(?:final answer|answer)\s*:\s*(.+)", text,
                           flags=re.IGNORECASE | re.DOTALL)
    return labeled.group(1).strip() if labeled else text


def _parse(text: str, answer_type: str):
    if answer_type == "identifier":
        return text if _IDENTIFIER.fullmatch(text) else None
    if answer_type == "ordered_identifiers":
        parts = tuple(part.strip() for part in text.split(","))
        return parts if all(_IDENTIFIER.fullmatch(part) for part in parts) else None
    pattern = _INTEGER if answer_type == "integer" else _DECIMAL
    return Decimal(text) if pattern.fullmatch(text) else None


def score_task(prediction: str, references: Sequence[str], answer_type: str) -> dict:
    """Score one answer with an explicit task type and validated reference aliases.

    Invalid reference schemas raise ValueError rather than silently mis-score an
    evaluation. Prediction parsing is gold-blind. Execution failure overrides
    remain the caller's responsibility, even when stale prediction text matches.
    For QA only, the existing alias-aware exact/F1 semantics are delegated intact.
    """
    if answer_type not in ANSWER_TYPES:
        raise ValueError(f"Unsupported answer_type: {answer_type!r}")
    if not isinstance(prediction, str):
        raise ValueError("Prediction must be a string.")
    if (isinstance(references, (str, bytes)) or not isinstance(references, Sequence)
            or not references or any(not isinstance(ref, str) or not ref.strip() for ref in references)):
        raise ValueError("References must be a nonempty sequence of nonempty strings.")
    if answer_type == "qa":
        result = score_strict_qa(prediction, references)
        return {**result, "qa_scoring_version": result["scoring_version"],
                "scoring_version": SCORING_VERSION, "answer_type": answer_type}

    expected = [_parse(ref.strip(), answer_type) for ref in references]
    if any(value is None for value in expected):
        raise ValueError(f"References do not conform to {answer_type!r} syntax.")
    if answer_type == "ordered_identifiers" and len({len(value) for value in expected}) != 1:
        raise ValueError("Ordered identifier aliases must have the same cardinality.")
    extracted = _whole_answer(prediction)
    actual = _parse(extracted, answer_type)
    # Keep the result JSON-serializable without converting Decimal to float.
    parsed = str(actual) if isinstance(actual, Decimal) else actual
    return {"strict_correct": actual is not None and actual in expected,
            "scoring_version": SCORING_VERSION, "answer_type": answer_type,
            "strict_extracted_answer": extracted, "parsed_answer": parsed}
