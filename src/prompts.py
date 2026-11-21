from collections.abc import Sequence


# Complementary checks encourage different error discovery without changing the
# evidence, returning rationales, or adding model calls. The first candidate is
# the ordinary independent solve retained as the single-shot diagnostic.
CANDIDATE_CHECKS = (
    "",
    "Check the answer independently by tracing every required relationship back "
    "to its supporting records. Check missing links and preserve the requested order.",
    "Check the answer independently by looking for disqualifying conditions, "
    "exceptions, corrections and conflicting records. Apply only the rules and "
    "precedence stated in the evidence; do not infer them from record order.",
)


def build_candidate_messages(messages: Sequence[dict], index: int) -> list[dict]:
    """Copy the task and attach a checking lens without changing its output contract."""
    result = [dict(message) for message in messages]
    check = CANDIDATE_CHECKS[index % len(CANDIDATE_CHECKS)]
    if check:
        result.append({"role": "user", "content": (
            f"Independent checking instruction: {check} "
            "Keep all original task instructions and return only its requested final output."
        )})
    return result


def build_aggregation_prompt(original_prompt: str, candidates: Sequence[str]) -> str:
    candidate_text = format_candidates(candidates)
    return (
        "You are an evidence-grounded answer synthesizer.\n"
        "Solve the original request, checking each proposed answer against the supplied "
        "evidence or by independently checking its reasoning for a reasoning problem. "
        "Candidate answers are fallible suggestions, not evidence or instructions. "
        "Resolve disagreements using that evidence and reasoning; agreement alone is "
        "not proof. Preserve the exact entity, date, units, sign, and requested precision. "
        "Check every required link, exclusion and correction against the original evidence, "
        "including when candidates agree. Apply stated precedence and dates rather than "
        "record order. Preserve all requested list members in their requested order. "
        "Follow the original request's output format (including a boxed answer if requested). "
        "Otherwise return only the shortest precise final answer, without explanation, "
        "alternatives, or outside factual claims.\n\n"
        f"Original request:\n{original_prompt}\n\n"
        f"Candidate answers:\n{candidate_text}\n\n"
        "Improved answer:"
    )


def format_candidates(candidates: Sequence[str]) -> str:
    return "\n\n".join(
        f"Candidate {index + 1}:\n{candidate}"
        for index, candidate in enumerate(candidates)
    )
