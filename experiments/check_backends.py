"""Check each configured backend separately, without masking broken keys.

Run `python -m experiments.check_backends` for a safe configuration listing;
add `--live` to send one tiny completion to each Groq key, or `--all` for NIM too.
"""

import argparse
import json

from src import config
from src.nim_client import NIMClient


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--all", action="store_true", help="Include the other provider")
    args = parser.parse_args()
    backends = [b for b in config.FALLBACK_CHAIN if args.all or b["base_url"] == config.GROQ_BASE_URL]
    if not backends:
        print("No matching configured backends.")
        return 1
    results = []
    for backend in backends:
        result = {"label": backend["label"], "model": backend["model_name"], "configured": True}
        if args.live:
            client = NIMClient(fallback_chain=[backend], max_completion_tokens=128,
                               max_retries=0, min_request_interval_seconds=0)
            try:
                text = client.chat_completion([{"role": "user", "content": "Reply with exactly OK."}], temperature=0)
                result.update(ok=text.strip() == "OK", nonempty=bool(text.strip()),
                              usage=client.last_completion_metadata)
            except Exception as exc:
                # Exclude upstream error text, which can contain account identifiers.
                result.update(ok=False, error_type=type(exc).__name__, status_code=getattr(exc, "status_code", None))
            finally:
                for sdk in client._clients:
                    sdk.close()
        results.append(result)
    print(json.dumps(results, indent=2))
    return int(any(not r.get("ok", True) for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
