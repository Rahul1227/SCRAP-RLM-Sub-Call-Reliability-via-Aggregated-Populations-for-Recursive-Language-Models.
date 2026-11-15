"""Offline review probes. Run from the repository root; never calls a model API.

These characterize current gaps, rather than prescribe behavior after fixes.
"""

import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "rlm"))

from experiments import run_combined, run_multibench
from experiments.compare_runs import compare_runs
from src.nim_client import EmptyResponseError, NIMClient
from src.qa_metrics import score_strict_qa
from src.rlm_client import FallbackRLMClient
from test_verification_protocol import VerificationProtocolTests


def main():
    results = {}
    harness = VerificationProtocolTests()
    result, protocol, calls = harness.run_protocol([
        "```repl\nverify.__self__.protocol.answer = 'fabricated'\n```"
    ])
    assert result.response == "fabricated" and protocol.attempts == 0
    assert not any(temp == 0.7 for _, temp in calls)
    results["verification_state_bypass"] = {
        "accepted_answer": result.response,
        "actual_verifier_calls": sum(temp == 0.7 for _, temp in calls),
        "audit_claimed_subcalls": protocol.audit()["rlm_subcalls"],
    }

    _, protocol, _ = harness.run_protocol(["```repl\nverify('Paris')\n```"])
    assert protocol.selected_passages == ["Paris"]
    results["isolated_answer_span_accepted"] = protocol.selected_passages

    extractor = object.__new__(NIMClient)
    response = SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content="partial answer"), finish_reason="length")])
    assert extractor._extract_text(response) == "partial answer"
    results["truncated_response_accepted"] = extractor._extract_text(response)

    backend = [{"label": "offline", "api_key": "placeholder",
                "base_url": "https://example.invalid/v1", "model_name": "offline",
                "extra_body": None}]
    sleeper = Mock()
    with patch("src.nim_client.OpenAI"):
        clients = [NIMClient(fallback_chain=backend, sender=Mock(return_value="answer"),
                             min_request_interval_seconds=8, sleep=sleeper)
                   for _ in range(2)]
    for client in clients:
        client.chat_completion([{"role": "user", "content": "question"}])
    assert sleeper.call_count == 0
    results["two_clients_have_no_shared_pacing"] = {"configured_interval_seconds": 8,
                                                    "pacing_sleep_calls": sleeper.call_count}

    class RetryClient(NIMClient):
        def _send_completion(self, messages, temperature, backend_index=None):
            failed = len(self._request_state.attempt_history) == 1
            self._request_state.metadata = {"model_name": "offline", "backend_label": "offline",
                "prompt_tokens": 11 if failed else 2, "completion_tokens": 9 if failed else 3,
                "total_tokens": 20 if failed else 5}
            if failed:
                raise EmptyResponseError("scripted empty first response")
            return "answer"

    with patch("src.nim_client.OpenAI"):
        retry = RetryClient(fallback_chain=backend, max_retries=1,
                            min_request_interval_seconds=0, sleep=Mock())
    adapter = FallbackRLMClient(model_name="offline", client=retry)
    adapter.completion("question")
    recorded = adapter.get_last_usage()
    all_tokens = sum(event.get("total_tokens", 0)
                     for event in retry.last_completion_metadata["attempt_history"])
    assert all_tokens == 25 and recorded.total_input_tokens + recorded.total_output_tokens == 5
    results["rlm_retry_usage_dropped"] = {"provider_reported_tokens_all_attempts": all_tokens,
        "adapter_recorded_tokens": recorded.total_input_tokens + recorded.total_output_tokens,
        "adapter_recorded_calls": recorded.total_calls}

    manifest_path = ROOT / "results/metrics/multibench_eval/matched_v1/run_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    conditions = ("baseline_rlm", "baseline_rsa_long_context", "combined")
    runs = []
    for condition in conditions:
        recorded_path = Path(manifest["runs"][condition])
        path = recorded_path if recorded_path.is_file() else manifest_path.parent / recorded_path.name
        runs.append(json.loads(path.read_text(encoding="utf-8")))
    changed = copy.deepcopy(runs)
    changed[2]["run_config"]["consensus_guard_min_votes"] = 99
    compare_runs(changed)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "combined.json"
        path.write_text(json.dumps(changed[2]), encoding="utf-8")
        rows = json.loads((manifest_path.parent / "dataset.json").read_text(encoding="utf-8"))
        run_multibench.verify_run(path, "combined", rows, manifest["dataset_sha256"])
    results["changed_consensus_guard_accepted"] = {
        "combined_guard": 99, "both_comparison_and_run_validation_accept": True}

    results["generic_qa_metric_false_equivalence"] = {
        "negative_5_matches_positive_5": score_strict_qa("-5", ["5"])["strict_correct"],
        "decimal_1_5_matches_integer_15": score_strict_qa("1.5", ["15"])["strict_correct"],
    }
    assert all(results["generic_qa_metric_false_equivalence"].values())

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "combined_fixed.json"
        path.write_text('{"existing": "completed items"}', encoding="utf-8")
        with patch.object(run_combined.config, "RESULTS_METRICS_DIR", directory), \
                patch.object(run_combined.json, "dump", side_effect=OSError("scripted write failure")):
            try:
                run_combined.write_metrics("combined", {"new": "data"}, timestamp="fixed")
            except OSError:
                pass
        assert path.read_bytes() == b""
        results["failed_checkpoint_destroys_previous_snapshot"] = {"remaining_bytes": path.stat().st_size}

    output = Path(__file__).with_name("probe_results.json")
    output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
