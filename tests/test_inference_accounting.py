import unittest
from concurrent.futures import ThreadPoolExecutor

from src import inference_accounting as accounting
from experiments.run_combined import add_rlm_to_path

add_rlm_to_path()
from src.rlm_client import FallbackRLMClient


class InferenceAccountingTests(unittest.TestCase):
    def setUp(self):
        accounting.reset()

    def test_retains_failed_attempt_tokens_and_counts_across_threads(self):
        metadata = {"success": True, "attempt_history": [
            {"prompt_tokens": 100, "completion_tokens": 1000, "success": False},
            {"prompt_tokens": 100, "completion_tokens": 20, "success": True}]}
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(accounting.record, [metadata] * 20))
        result = accounting.snapshot()
        self.assertEqual(result["logical_calls"], 20)
        self.assertEqual(result["physical_attempts"], 40)
        self.assertEqual(result["completion_tokens"], 20400)
        accounting.reset()
        self.assertEqual(accounting.snapshot()["physical_attempts"], 0)

    def test_adapter_records_even_when_completion_raises(self):
        class BrokenClient:
            last_completion_metadata = {"attempt_history": [{"success": False}]}

            def chat_completion(self, *args):
                raise RuntimeError("request failed")

        adapter = FallbackRLMClient(client=BrokenClient())
        with self.assertRaises(RuntimeError):
            adapter.completion("q")
        self.assertEqual(accounting.snapshot()["physical_attempts"], 1)
        self.assertEqual(accounting.snapshot()["successful_calls"], 0)


if __name__ == "__main__":
    unittest.main()
