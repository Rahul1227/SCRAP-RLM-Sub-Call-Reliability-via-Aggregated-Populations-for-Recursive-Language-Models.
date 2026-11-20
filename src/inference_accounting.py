"""Per-item direct-client telemetry, independent of successful RLM trajectories.

Runners process items sequentially; the lock also covers RLM handler threads.
Only numeric counters are retained, never prompts, credentials or responses.
"""

import threading

_lock = threading.Lock()
_records = []


def reset():
    with _lock:
        _records.clear()


def record(metadata):
    history = metadata.get("attempt_history", [])
    with _lock:
        _records.append({
            "logical_calls": 1,
            "physical_attempts": len(history),
            "successful_calls": int(bool(metadata.get("success"))),
            "prompt_tokens": sum(event.get("prompt_tokens", 0) for event in history),
            "completion_tokens": sum(event.get("completion_tokens", 0) for event in history),
            "responses_with_usage": sum("prompt_tokens" in event for event in history),
        })


def snapshot():
    with _lock:
        fields = ("logical_calls", "physical_attempts", "successful_calls", "prompt_tokens",
                  "completion_tokens", "responses_with_usage")
        return {"schema_version": "direct-inference-v1",
                **{key: sum(row[key] for row in _records) for key in fields}}
