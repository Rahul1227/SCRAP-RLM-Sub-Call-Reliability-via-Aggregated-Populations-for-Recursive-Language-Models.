import asyncio
import importlib
import unittest
from unittest.mock import patch

from experiments.run_combined import (
    ERROR_PLACEHOLDER,
    add_rlm_to_path,
    build_run_output,
    direct_subcall_backend_kwargs,
    root_backend_kwargs,
)

add_rlm_to_path()

from rlm import RLM
from rlm.clients.base_lm import BaseLM
from rlm.core.lm_handler import LMHandler
from rlm.logger import RLMLogger
from src.rlm_client import BACKEND_NAME, FallbackRLMClient, register_fallback_backend


class FakeClient:
    def __init__(self, max_completion_tokens=1000):
        self.cap = max_completion_tokens
        self.calls = []
        self.last_completion_metadata = {
            "model_name": "actual-fallback-model",
            "prompt_tokens": 17,
            "completion_tokens": 5,
        }

    def chat_completion(self, messages, temperature):
        self.calls.append((messages, temperature))
        return "verified answer"


class RLMIntegrationTests(unittest.TestCase):
    def test_rlm_completion_calls_fallback_for_root_and_verification(self):
        instances = []

        class ProtocolClient(FakeClient):
            def __init__(self, max_completion_tokens=1000):
                super().__init__(max_completion_tokens)
                instances.append(self)

            def chat_completion(self, messages, temperature):
                self.calls.append((messages, temperature))
                if temperature == 0.7:
                    return "verified answer"
                return (
                    "```repl\n"
                    "answer['content'] = llm_query('Verify the supplied passage')\n"
                    "answer['ready'] = True\n```"
                )

        with patch("src.rlm_client.NIMClient", ProtocolClient):
            rlm = RLM(
                backend=BACKEND_NAME,
                backend_kwargs=root_backend_kwargs(),
                other_backends=[BACKEND_NAME],
                other_backend_kwargs=[direct_subcall_backend_kwargs()],
                sub_sampling_args={"temperature": 0.7},
                max_depth=1,
                max_iterations=2,
                orchestrator=False,
                logger=RLMLogger(),
            )
            result = rlm.completion("A passage with the verified answer.")
        self.assertEqual(result.response, "verified answer")
        self.assertEqual(sum(len(client.calls) for client in instances), 2)
        self.assertEqual(result.usage_summary.total_input_tokens, 34)

    def test_adapter_preserves_sampling_and_tracks_actual_model_usage(self):
        with patch("src.rlm_client.NIMClient", FakeClient):
            client = FallbackRLMClient(
                model_name="primary", sampling_args={"temperature": 0.4, "max_tokens": 1234}
            )
        self.assertEqual(client.client.cap, 1234)
        self.assertEqual(client.completion("question"), "verified answer")
        self.assertEqual(client.client.calls, [([{"role": "user", "content": "question"}], 0.4)])
        self.assertEqual(client.get_last_usage().total_input_tokens, 17)
        usage = client.get_usage_summary().to_dict()["model_usage_summaries"]
        self.assertEqual(usage["actual-fallback-model"]["total_calls"], 1)
        self.assertNotIn("primary", usage)

    def test_async_adapter_tracks_usage(self):
        client = FallbackRLMClient(client=FakeClient())
        self.assertEqual(asyncio.run(client.acompletion("question")), "verified answer")
        self.assertEqual(client.get_last_usage().total_output_tokens, 5)

    def test_baseline_mirrors_fallback_for_subcalls(self):
        baseline = RLM(
            backend=BACKEND_NAME,
            backend_kwargs=root_backend_kwargs(),
            other_backends=[BACKEND_NAME],
            other_backend_kwargs=[direct_subcall_backend_kwargs()],
            sub_sampling_args={"temperature": 0.7},
        )
        self.assertEqual(baseline.other_backends, [BACKEND_NAME])
        runtime = importlib.import_module("rlm.core.rlm")
        with patch("src.rlm_client.NIMClient", FakeClient):
            root = runtime.get_client(baseline.backend, baseline.backend_kwargs)
            sub = runtime.get_client(baseline.other_backends[0], baseline.other_backend_kwargs[0])
        handler = LMHandler(root, other_backend_client=sub)
        self.assertIs(handler.get_client(depth=0), root)
        self.assertIs(handler.get_client(depth=1), sub)
        self.assertIsInstance(root, BaseLM)
        self.assertEqual(sub.sampling_args["temperature"], 0.7)

    def test_registration_is_idempotent_and_delegates_other_backends(self):
        runtime = importlib.import_module("rlm.core.rlm")
        before = runtime.get_client
        register_fallback_backend()
        self.assertIs(runtime.get_client, before)
        with self.assertRaisesRegex(ValueError, "Unknown backend"):
            runtime.get_client("missing-backend", {})

    def test_failures_include_execution_errors_and_empty_answers(self):
        examples = [{"id": str(i), "question": "q", "answer": "right"} for i in range(3)]
        run = build_run_output("combined", examples, [ERROR_PLACEHOLDER, "", "right"], [])
        self.assertAlmostEqual(run["summary"]["failure_rate"], 2 / 3)
        self.assertTrue(run["examples"][0]["execution_failed"])
        self.assertFalse(run["examples"][2]["execution_failed"])


if __name__ == "__main__":
    unittest.main()
