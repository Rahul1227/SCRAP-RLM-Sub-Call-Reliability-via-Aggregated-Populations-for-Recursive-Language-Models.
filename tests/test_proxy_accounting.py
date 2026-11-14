import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("GROQ_API_KEY", "offline-test-key")

from fastapi import HTTPException
from src.proxy_server import ChatCompletionRequest, ProxyTelemetry, chat_completions


def recorded_completion(success=True):
    return {"success": success, "physical_attempts": 2, "attempt_history": [
        {"backend_label": "one", "model_name": "same-model", "success": False, "status_code": 429},
        {"backend_label": "two", "model_name": "same-model", "success": success,
         "prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
    ]}


class ProxyAccountingTests(unittest.TestCase):
    def test_provider_usage_and_backend_attempts_are_separate_from_logical_calls(self):
        telemetry = ProxyTelemetry()
        trace = SimpleNamespace(initial_candidates=["A", "A", "B"], rounds=[["A"]],
                                completions=[recorded_completion()] * 4,
                                method_version="test", selection_source="consensus")
        aggregator = SimpleNamespace(aggregate_with_trace=lambda messages: ("A", trace))
        with patch("src.proxy_server.aggregator", aggregator), patch("src.proxy_server.telemetry", telemetry):
            response = chat_completions(ChatCompletionRequest(messages=[{"role": "user", "content": "Question"}]))
        self.assertEqual(response.usage.prompt_tokens, 48)
        self.assertEqual(response.usage.completion_tokens, 12)
        metrics = telemetry.snapshot()
        self.assertEqual(metrics["upstream_calls"], 4)
        self.assertEqual(metrics["physical_attempts"], 8)
        self.assertEqual(metrics["backend_calls"], {"one:same-model": 4, "two:same-model": 4})

    def test_upstream_failure_is_explicit_and_partial_work_is_retained(self):
        telemetry = ProxyTelemetry()
        exc = RuntimeError("upstream unavailable")
        exc.aggregation_completions = [recorded_completion(False)]

        def fail(messages):
            raise exc

        with patch("src.proxy_server.aggregator", SimpleNamespace(aggregate_with_trace=fail)), patch("src.proxy_server.telemetry", telemetry):
            with self.assertRaises(HTTPException) as raised:
                chat_completions(ChatCompletionRequest(messages=[{"role": "user", "content": "Question"}]))
        self.assertEqual(raised.exception.status_code, 502)
        self.assertEqual(telemetry.snapshot()["logical_calls_including_failed"], 1)
        self.assertEqual(telemetry.snapshot()["physical_attempts"], 2)
        self.assertEqual(telemetry.snapshot()["failures"], 1)


if __name__ == "__main__":
    unittest.main()
