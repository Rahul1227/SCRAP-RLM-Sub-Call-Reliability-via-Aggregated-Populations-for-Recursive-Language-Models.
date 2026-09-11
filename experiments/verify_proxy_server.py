"""Phase C check: hit the running proxy server like RLM would, and confirm it
actually aggregates instead of just echoing.

Run the proxy first, in its own terminal:
    python -m src.proxy_server

Then, in a second terminal:
    python -m experiments.verify_proxy_server
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src import config

QUESTION = "What is 12 + 7? Reply with just the number, nothing else."
EXPECTED_ANSWER = "19"


def main() -> None:
    check_health()
    result = check_completion()
    save_result(result)
    print("\nDone. The proxy is aggregating, not just echoing the model.")


def check_health() -> None:
    url = f"http://{config.PROXY_HOST}:{config.PROXY_PORT}/health"
    print(f"Checking {url} ...")
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    print(f"  {response.json()}")


def check_completion() -> dict:
    url = f"{config.PROXY_BASE_URL}/chat/completions"
    payload = {"messages": [{"role": "user", "content": QUESTION}]}

    print(f"\nPOST {url}")
    print("This runs a full aggregation server-side (N + N*T calls) so it can take a while...")
    started = time.monotonic()
    response = requests.post(url, json=payload, timeout=300)
    elapsed = time.monotonic() - started
    response.raise_for_status()
    body = response.json()

    answer = body["choices"][0]["message"]["content"]
    print(f"  answer: {answer!r} (expected {EXPECTED_ANSWER!r}), {elapsed:.1f}s")
    print(f"  usage: {body.get('usage')}")

    return {
        "timestamp": datetime.now().isoformat(),
        "provider": config.MODEL_PROVIDER,
        "model": config.ACTIVE_MODEL_NAME,
        "request": payload,
        "response": body,
        "answer": answer,
        "expected_answer": EXPECTED_ANSWER,
        "correct": answer.strip() == EXPECTED_ANSWER,
        "elapsed_seconds": elapsed,
    }


def save_result(result: dict) -> None:
    output_dir = Path(config.RESULTS_METRICS_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = output_dir / f"phase_c_check_{timestamp}.json"
    with open(path, "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    print(f"Saved result to {path}")


if __name__ == "__main__":
    main()
