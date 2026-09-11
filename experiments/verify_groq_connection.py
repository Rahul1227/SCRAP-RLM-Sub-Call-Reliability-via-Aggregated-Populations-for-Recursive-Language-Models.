"""Standalone Groq connectivity check -- run this before wiring Groq into the
project. Uses the OpenAI-compatible client (already a dependency) rather than
the separate `groq` package, so no new dependency is needed.

Run with: python -m experiments.verify_groq_connection
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Plain instruct models, not the agentic `groq/compound` system -- see the
# reasoning for this in the chat this script came from. llama-3.3-70b-versatile
# and llama-3.1-8b-instant are deprecated to Enterprise-only as of this account;
# openai/gpt-oss-120b and openai/gpt-oss-20b are the current replacements.
PLAIN_MODEL = "openai/gpt-oss-120b"
PLAIN_MODEL_SMALL = "openai/gpt-oss-20b"
COMPOUND_MODEL = "groq/compound"


def main() -> None:
    if not GROQ_API_KEY:
        raise SystemExit("GROQ_API_KEY not found in .env.")

    client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)

    print(f"=== Testing plain model: {PLAIN_MODEL} ===")
    test_model(client, PLAIN_MODEL)

    print(f"\n=== Testing smaller plain model: {PLAIN_MODEL_SMALL} ===")
    test_model(client, PLAIN_MODEL_SMALL)

    print(f"\n=== Testing compound system (for comparison only, not for production use): {COMPOUND_MODEL} ===")
    test_model(client, COMPOUND_MODEL)


def test_model(client: OpenAI, model: str) -> None:
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Reply with exactly the word OK."}],
        )
        print(f"Reply: {response.choices[0].message.content!r}")
        print(f"Usage: {response.usage}")
    except Exception as exc:
        print(f"FAILED: {exc}")


if __name__ == "__main__":
    main()
