"""Verify request-size rejection without any physical API calls."""

import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("GROQ_API_KEY", "test-placeholder")

from src.nim_client import InputBudgetError, NIMClient, request_token_upper_bound


class RequestBudgetTests(unittest.TestCase):
    def make_client(self, **options):
        kwargs = {
            "fallback_chain": [{"label": "offline", "api_key": "test-placeholder",
                                "base_url": "https://example.invalid/v1", "model_name": "test",
                                "extra_body": None}],
            "max_completion_tokens": 1000, "max_input_characters": 0,
            "max_request_token_bound": 1200, "max_retries": 0,
            "min_request_interval_seconds": 0, "sender": Mock(return_value="answer"),
            "sleep": Mock(),
        }
        kwargs.update(options)
        with patch("src.nim_client.OpenAI"):
            return NIMClient(**kwargs)

    def test_utf8_bound_includes_every_message_and_reserved_completion(self):
        messages = [{"role": "system", "content": "rules"},
                    {"role": "user", "content": "東京🙂"}]
        self.assertEqual(request_token_upper_bound(messages, 1000), 5 + 10 + 128 + 1000)

    def test_exact_boundary_sends_original_evidence_without_truncation(self):
        messages = [{"role": "user", "content": "x" * 136}]
        client = self.make_client()
        self.assertEqual(client.chat_completion(messages, 0.7), "answer")
        client._sender.assert_called_once_with(messages, 0.7)
        self.assertEqual(len(client._sender.call_args.args[0][0]["content"]), 136)
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 1)

    def test_one_byte_over_budget_rejected_before_sender_or_retry(self):
        client = self.make_client(max_retries=8)
        with self.assertRaisesRegex(InputBudgetError, "1201 exceeds 1200"):
            client.chat_completion([{"role": "user", "content": "x" * 137}])
        client._sender.assert_not_called()
        client._sleep.assert_not_called()
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 0)
        self.assertEqual(client.last_completion_metadata["attempt_history"], [])

    def test_unicode_bytes_can_exceed_bound_with_few_characters(self):
        client = self.make_client()
        with self.assertRaises(InputBudgetError):
            client.chat_completion([{"role": "user", "content": "🙂" * 35}])
        client._sender.assert_not_called()

    def test_increasing_reserved_output_can_make_same_prompt_invalid(self):
        messages = [{"role": "user", "content": "x" * 36}]
        permitted = self.make_client(max_completion_tokens=1100)
        self.assertEqual(permitted.chat_completion(messages), "answer")
        refused = self.make_client(max_completion_tokens=1101)
        with self.assertRaises(InputBudgetError):
            refused.chat_completion(messages)
        refused._sender.assert_not_called()

    def test_disabled_bound_preserves_existing_character_limit(self):
        client = self.make_client(max_request_token_bound=0)
        self.assertEqual(client.chat_completion([{"role": "user", "content": "x" * 10000}]), "answer")
        limited = self.make_client(max_request_token_bound=0, max_input_characters=40)
        with self.assertRaises(InputBudgetError):
            limited.chat_completion([{"role": "user", "content": "123456789"}])
        limited._sender.assert_not_called()

    def test_rejected_request_clears_previous_success_metadata(self):
        client = self.make_client()
        client.chat_completion([{"role": "user", "content": "small"}])
        self.assertTrue(client.last_completion_metadata["success"])
        with self.assertRaises(InputBudgetError):
            client.chat_completion([{"role": "user", "content": "x" * 500}])
        self.assertNotIn("success", client.last_completion_metadata)
        self.assertEqual(client.last_completion_metadata["physical_attempts"], 0)

    def test_negative_bound_and_nonpositive_output_reservation_rejected(self):
        for options in ({"max_request_token_bound": -1}, {"max_completion_tokens": 0}):
            with self.assertRaises(ValueError):
                self.make_client(**options)


if __name__ == "__main__":
    unittest.main()
