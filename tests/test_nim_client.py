import os
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from openai import APIConnectionError, OpenAI

os.environ.setdefault("GROQ_API_KEY", "test-placeholder")

from src.nim_client import EmptyResponseError, InputBudgetError, NIMClient


def backend(label):
    return {"label": label, "api_key": "test-" + label,
            "base_url": "https://example.invalid/v1", "model_name": label,
            "extra_body": {"reasoning_effort": "low"}}


def error(status, message="", code=None, headers=None):
    exc = RuntimeError(message)
    exc.status_code = status
    exc.code = code
    exc.response = SimpleNamespace(headers=headers or {})
    return exc


class FallbackTests(unittest.TestCase):
    def test_partial_filtered_and_tool_outputs_cannot_be_accepted(self):
        client = self.make_client()
        for reason in ("length", "content_filter", "tool_calls", "function_call"):
            response = SimpleNamespace(choices=[SimpleNamespace(
                finish_reason=reason, message=SimpleNamespace(content="plausible partial answer"))])
            with self.subTest(reason=reason), self.assertRaises((EmptyResponseError, ValueError)):
                client._extract_text(response)
        valid = SimpleNamespace(choices=[SimpleNamespace(
            finish_reason="stop", message=SimpleNamespace(content="complete"))])
        self.assertEqual(client._extract_text(valid), "complete")

    def test_truncation_retries_are_bounded_and_preserve_attempt_usage(self):
        def response(reason, text):
            return SimpleNamespace(model="one", usage=SimpleNamespace(
                prompt_tokens=10, completion_tokens=5, total_tokens=15), choices=[
                    SimpleNamespace(finish_reason=reason, message=SimpleNamespace(content=text))])
        client = self.make_client(fallback_chain=[backend("one")])
        create = client._clients[0].chat.completions.create
        create.side_effect = [response("length", "partial"), response("stop", "complete")]
        self.assertEqual(client.chat_completion([]), "complete")
        history = client.last_completion_metadata["attempt_history"]
        self.assertEqual([event["success"] for event in history], [False, True])
        self.assertEqual(sum(event["total_tokens"] for event in history), 30)
        create.side_effect = None
        create.return_value = response("length", "partial")
        create.reset_mock()
        with self.assertRaises(EmptyResponseError):
            client.chat_completion([])
        self.assertEqual(create.call_count, 2)

    def make_client(self, sender=None, **overrides):
        options = dict(fallback_chain=[backend("one"), backend("two"), backend("three")],
                       max_retries=1, min_request_interval_seconds=0,
                       initial_backoff_seconds=1, sender=sender, sleep=Mock())
        options.update(overrides)
        with patch("src.nim_client.OpenAI"):
            return NIMClient(**options)

    def test_three_key_order_on_quota_and_billing(self):
        sender = Mock(side_effect=[error(429, "Tokens per day (TPD)"),
                                   error(402, "payment required"), "OK"])
        client = self.make_client(sender)
        self.assertEqual(client.chat_completion([]), "OK")
        self.assertEqual(client.model_name, "three")
        client._sleep.assert_not_called()

    def test_invalid_key_fails_over_without_wait(self):
        client = self.make_client(Mock(side_effect=[error(401), "OK"]))
        self.assertEqual(client.chat_completion([]), "OK")
        self.assertEqual(client.model_name, "two")
        client._sleep.assert_not_called()

    def test_quota_code_without_429_fails_over(self):
        client = self.make_client(Mock(side_effect=[error(400, code="insufficient_quota"), "OK"]))
        self.assertEqual(client.chat_completion([]), "OK")
        client._sleep.assert_not_called()

    def test_transient_retry_then_fallback(self):
        client = self.make_client(Mock(side_effect=[error(429), error(429), "OK"]))
        self.assertEqual(client.chat_completion([]), "OK")
        self.assertEqual(client.model_name, "two")
        client._sleep.assert_called_once_with(1)

    def test_retry_after_header_takes_priority(self):
        client = self.make_client(Mock(side_effect=[error(429, "try again in 1s",
                                                        headers={"retry-after": "4"}), "OK"]))
        self.assertEqual(client.chat_completion([]), "OK")
        client._sleep.assert_called_once_with(4.5)

    def test_long_retry_wait_uses_next_backend_without_early_retry(self):
        client = self.make_client(Mock(side_effect=[error(429, headers={"retry-after": "300"}), "OK"]),
                                  max_backoff_seconds=10)
        self.assertEqual(client.chat_completion([]), "OK")
        self.assertEqual(client.model_name, "two")
        client._sleep.assert_not_called()

    def test_long_retry_wait_at_last_backend_raises_original(self):
        exc = error(429, headers={"retry-after": "300"})
        client = self.make_client(Mock(side_effect=exc), fallback_chain=[backend("one")])
        with self.assertRaises(RuntimeError) as caught:
            client.chat_completion([])
        self.assertIs(caught.exception, exc)
        client._sleep.assert_not_called()

    def test_server_capacity_and_connection_errors_retry(self):
        errors = [error(503), error(498), APIConnectionError(request=httpx.Request("POST", "https://example.invalid"))]
        for exc in errors:
            with self.subTest(exc=exc):
                client = self.make_client(Mock(side_effect=[exc, "OK"]))
                self.assertEqual(client.chat_completion([]), "OK")
                client._sleep.assert_called_once_with(1)

    def test_bad_request_does_not_rotate_keys(self):
        exc = error(400, "malformed prompt")
        sender = Mock(side_effect=exc)
        client = self.make_client(sender)
        with self.assertRaises(RuntimeError):
            client.chat_completion([])
        self.assertEqual(sender.call_count, 1)
        self.assertEqual(client.model_name, "one")

    def test_hallucinated_tool_generation_retries_same_backend(self):
        sender = Mock(side_effect=[error(400, code="tool_use_failed"), "OK"])
        client = self.make_client(sender)
        self.assertEqual(client.chat_completion([]), "OK")
        self.assertEqual(client.model_name, "one")
        self.assertEqual(sender.call_count, 2)
        client._sleep.assert_called_once_with(1)
        attempts = client.last_completion_metadata["attempt_history"]
        self.assertEqual([attempt["backend_label"] for attempt in attempts], ["one", "one"])
        self.assertEqual(attempts[0]["error_code"], "tool_use_failed")
        self.assertEqual([attempt["success"] for attempt in attempts], [False, True])

    def test_hallucinated_tool_generation_exhaustion_does_not_rotate_keys(self):
        exc = error(400, code="tool_use_failed")
        sender = Mock(side_effect=exc)
        client = self.make_client(sender, max_retries=2)
        with self.assertRaises(RuntimeError) as caught:
            client.chat_completion([])
        self.assertIs(caught.exception, exc)
        self.assertEqual(sender.call_count, 3)
        self.assertEqual(client.model_name, "one")
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 3)

    def test_structured_tool_generation_error_is_recognized(self):
        for body in (
            {"error": {"code": "tool_use_failed"}},
            {"code": "tool_use_failed"},
            {"error": {"type": "invalid_request_error", "message": "Tool choice is none, but model called a tool"}},
        ):
            with self.subTest(body=body):
                exc = error(400)
                exc.body = body
                client = self.make_client(Mock(side_effect=[exc, "OK"]))
                self.assertEqual(client.chat_completion([]), "OK")
                self.assertEqual(client.model_name, "one")

    def test_tool_error_text_alone_does_not_reclassify_malformed_request(self):
        exc = error(400, "Tool choice is none, but model called a tool")
        sender = Mock(side_effect=exc)
        client = self.make_client(sender)
        with self.assertRaises(RuntimeError):
            client.chat_completion([])
        sender.assert_called_once()

    def test_request_too_large_tries_different_account_without_retry(self):
        client = self.make_client(Mock(side_effect=[error(413, code="rate_limit_exceeded"), "OK"]))
        self.assertEqual(client.chat_completion([]), "OK")
        self.assertEqual(client.last_completion_metadata["backend_label"], "two")
        self.assertEqual(client.model_name, "one")
        client._sleep.assert_not_called()

    def test_oversized_request_does_not_strand_next_compact_request(self):
        sender = Mock(side_effect=[error(413), error(413), error(413), "compact OK"])
        client = self.make_client(sender)
        with self.assertRaises(RuntimeError):
            client.chat_completion([])
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 3)
        self.assertEqual(client.chat_completion([]), "compact OK")
        self.assertEqual(client.last_completion_metadata["backend_label"], "one")

    def test_input_budget_fails_before_spending_api_calls(self):
        sender = Mock()
        client = self.make_client(sender, max_input_characters=40)
        with self.assertRaises(InputBudgetError):
            client.chat_completion([{"role": "user", "content": "x" * 41}])
        sender.assert_not_called()
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 0)

    def test_all_backends_exhausted_raises(self):
        exc = error(429)
        sender = Mock(side_effect=exc)
        client = self.make_client(sender)
        with self.assertRaises(RuntimeError):
            client.chat_completion([])
        self.assertEqual(sender.call_count, 6)

    def test_blank_response_retried(self):
        client = self.make_client(Mock(side_effect=[EmptyResponseError(), "OK"]))
        self.assertEqual(client.chat_completion([]), "OK")
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="  "))])
        with self.assertRaises(EmptyResponseError):
            client._extract_text(response)

    def test_duration_text_and_millisecond_headers(self):
        client = self.make_client()
        self.assertEqual(client._parse_suggested_wait_seconds(error(429, "Please try again in 2m3.5s")), 123.5)
        self.assertEqual(client._parse_suggested_wait_seconds(error(429, headers={"retry-after-ms": "250"})), .25)

    def test_backend_is_selected_after_waiting_for_slot(self):
        client = self.make_client()
        client._wait_for_request_slot = lambda: client._advance_backend(0)
        client._send_completion = Mock(return_value="OK")
        self.assertEqual(client.chat_completion([]), "OK")
        client._send_completion.assert_called_once_with([], None, 1)

    def test_sdk_requests_rotate_actual_authorization_and_preserve_options(self):
        client = self.make_client(max_retries=0)
        requests = []

        def handle(request):
            requests.append(request)
            if len(requests) < 3:
                return httpx.Response(401, json={"error": {"message": "invalid key"}})
            return httpx.Response(200, json={"id": "test", "object": "chat.completion", "created": 1,
                "model": "three", "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}})

        client._clients = [OpenAI(api_key=b["api_key"], base_url=b["base_url"], max_retries=0,
                                  http_client=httpx.Client(transport=httpx.MockTransport(handle)))
                           for b in client._backends]
        self.assertEqual(client.chat_completion([{"role": "user", "content": "OK"}], .4), "OK")
        self.assertEqual([r.headers["authorization"] for r in requests], ["Bearer test-one", "Bearer test-two", "Bearer test-three"])
        self.assertEqual(client.last_completion_metadata["backend_label"], "three")
        self.assertEqual(client.last_completion_metadata["total_tokens"], 3)
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 3)
        self.assertEqual([attempt["success"] for attempt in client.last_completion_metadata["attempt_history"]], [False, False, True])
        payload = json.loads(requests[-1].content)
        self.assertEqual(payload["model"], "three")
        self.assertEqual(payload["temperature"], .4)
        self.assertEqual(payload["max_completion_tokens"], client.max_completion_tokens)
        self.assertEqual(payload["reasoning_effort"], "low")
        for sdk in client._clients:
            sdk.close()

    def test_concurrent_failures_advance_once(self):
        client = self.make_client(max_concurrency=2)
        rendezvous = threading.Barrier(2)

        def send(messages, temperature, backend_index):
            if backend_index == 0:
                rendezvous.wait(timeout=5)
                raise error(401)
            return "OK"

        client._send_completion = send
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(client.chat_completion, []) for _ in range(2)]
            self.assertEqual([future.result(timeout=10) for future in futures], ["OK", "OK"])
        self.assertEqual(client.model_name, "two")

    def test_sdk_builtin_retries_disabled(self):
        with patch("src.nim_client.OpenAI") as constructor:
            NIMClient(fallback_chain=[backend("one")])
        self.assertEqual(constructor.call_args.kwargs["max_retries"], 0)

    def test_empty_backend_chain_rejected(self):
        with self.assertRaises(ValueError):
            self.make_client(fallback_chain=[])


if __name__ == "__main__":
    unittest.main()
