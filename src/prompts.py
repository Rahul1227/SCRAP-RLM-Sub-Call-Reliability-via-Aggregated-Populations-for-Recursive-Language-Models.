from collections.abc import Sequence


def build_aggregation_prompt(original_prompt: str, candidates: Sequence[str]) -> str:
    candidate_text = format_candidates(candidates)
    return (
        "You are improving answers to the same user request.\n"
        "Read the original request and the candidate answers. Combine the strongest parts, "
        "fix mistakes, and return one better final answer.\n\n"
        f"Original request:\n{original_prompt}\n\n"
        f"Candidate answers:\n{candidate_text}\n\n"
        "Improved answer:"
    )


def format_candidates(candidates: Sequence[str]) -> str:
    return "\n\n".join(
        f"Candidate {index + 1}:\n{candidate}"
        for index, candidate in enumerate(candidates)
    )
