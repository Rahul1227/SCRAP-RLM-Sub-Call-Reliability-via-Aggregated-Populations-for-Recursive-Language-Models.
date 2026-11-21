import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments import run_multibench


class RunMultibenchTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.rows = [{"id": f"item-{index}", "question": f"Question {index}?",
                      "answer": str(index), "answer_aliases": [str(index)], "split": "dev"}
                     for index in range(2)]
        self.config = {
            "benchmark_sha256": "frozen-dataset", "provider": "groq", "model": "openai/gpt-oss-120b",
            "reasoning_effort": "low", "max_completion_tokens": 1000,
            "max_input_characters": 16000, "max_request_token_bound": 7600,
            "allow_cross_provider_fallback": False, "population_size": 3,
            "aggregation_k": 2, "num_rounds": 1, "aggregation_outputs_per_round": 1,
            "aggregation_temperature": 0.7, "aggregation_seed": 7,
            "consensus_guard_min_votes": 2, "rlm_max_iterations": 6,
            "rlm_max_depth": 2, "rlm_max_concurrent_subcalls": 1,
        }
        self.run = {"condition": "baseline_rlm", "examples": copy.deepcopy(self.rows),
                    "run_config": self.config}

    def write_run(self, run=None):
        path = self.root / "run.json"
        path.write_text(json.dumps(self.run if run is None else run), encoding="utf-8")
        return path

    def test_verify_accepts_complete_matched_run_and_preserves_failures(self):
        self.run["examples"][0].update(execution_failed=True, prediction="", error_type="RateLimitError")
        run_multibench.verify_run(self.write_run(), "baseline_rlm", self.rows, "frozen-dataset")

    def test_verify_rejects_partial_wrong_condition_order_and_identity(self):
        variants = []
        partial = copy.deepcopy(self.run)
        partial["examples"].pop()
        variants.append(partial)
        condition = copy.deepcopy(self.run)
        condition["condition"] = "combined"
        variants.append(condition)
        order = copy.deepcopy(self.run)
        order["examples"].reverse()
        variants.append(order)
        identity = copy.deepcopy(self.run)
        identity["examples"][0]["id"] = "unrelated"
        variants.append(identity)
        for variant in variants:
            with self.subTest(variant=variant), self.assertRaisesRegex(ValueError, "mismatch|Incomplete"):
                run_multibench.verify_run(self.write_run(variant), "baseline_rlm", self.rows, "frozen-dataset")

    def test_verify_rejects_changed_dataset_fingerprint(self):
        with self.assertRaisesRegex(ValueError, "fingerprint|Dataset"):
            run_multibench.verify_run(self.write_run(), "baseline_rlm", self.rows, "different-dataset")

    def test_verify_rejects_changed_references_despite_matching_ids_and_hash(self):
        changes = {"question": "Another question?", "answer": "replacement", "answer_aliases": ["new alias"]}
        for key, replacement in changes.items():
            variant = copy.deepcopy(self.run)
            variant["examples"][0][key] = replacement
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, "reference mismatch"):
                run_multibench.verify_run(self.write_run(variant), "baseline_rlm", self.rows, "frozen-dataset")

    def test_verify_rejects_model_provider_budget_and_population_profile_drift(self):
        changes = {"provider": "nim", "model": "wrong-model", "reasoning_effort": "medium",
                   "max_completion_tokens": 2000, "max_input_characters": 20000,
                   "max_request_token_bound": 0, "allow_cross_provider_fallback": True,
                   "population_size": 4, "aggregation_k": 3, "num_rounds": 2,
                   "aggregation_outputs_per_round": 2, "aggregation_seed": 8,
                   "aggregation_temperature": 0.9, "consensus_guard_min_votes": 99,
                   "rlm_max_iterations": 99, "rlm_max_depth": 99,
                   "rlm_max_concurrent_subcalls": 99}
        for key, replacement in changes.items():
            variant = copy.deepcopy(self.run)
            variant["run_config"][key] = replacement
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, "profile mismatch"):
                run_multibench.verify_run(self.write_run(variant), "baseline_rlm", self.rows, "frozen-dataset")

    def test_environment_overrides_conflicting_profile_without_mutating_parent(self):
        inherited = {"MODEL_PROVIDER": "nim", "GROQ_MODEL_NAME": "wrong-model",
                     "MAX_EXAMPLES_PER_RUN": "1", "CONFIRM_LARGE_RUN": "no",
                     "GROQ_API_KEY": "local-test-key", "UNRELATED_SETTING": "preserved"}
        with patch.dict(os.environ, inherited, clear=True):
            before = dict(os.environ)
            env = run_multibench.make_environment("dev", self.root / "dataset.json",
                                                 self.root / "metrics", self.root / "logs", 43210)
            self.assertEqual(dict(os.environ), before)
        for key, value in run_multibench.PROFILE.items():
            self.assertEqual(env[key], value)
        self.assertEqual(env["GROQ_API_KEY"], "local-test-key")
        self.assertEqual(env["UNRELATED_SETTING"], "preserved")
        self.assertEqual(env["PROXY_BASE_URL"], "http://127.0.0.1:43210/v1")
        self.assertEqual(env["PROXY_PORT"], "43210")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(Path(env["SNIAH_BENCHMARK_PATH"]), (self.root / "dataset.json").resolve())
        self.assertEqual(Path(env["RESULTS_METRICS_DIR"]), (self.root / "metrics").resolve())
        self.assertEqual(Path(env["RESULTS_LOG_DIR"]), (self.root / "logs").resolve())

    def test_source_hashes_cover_project_python_and_change_with_bytes(self):
        src = self.root / "src"
        experiments = self.root / "experiments"
        src.mkdir()
        experiments.mkdir()
        first = src / "task.py"
        first.write_bytes(b"value = 1\n")
        second = experiments / "runner.py"
        second.write_bytes(b"pass\n")
        (self.root / ".env").write_text("GROQ_API_KEY=should-not-be-hashed", encoding="utf-8")
        with patch.object(run_multibench, "ROOT", self.root):
            before = run_multibench.source_hashes()
            self.assertEqual(set(before), {str(first.relative_to(self.root)), str(second.relative_to(self.root))})
            self.assertEqual(before[str(first.relative_to(self.root))], hashlib.sha256(first.read_bytes()).hexdigest())
            self.assertEqual(before, run_multibench.source_hashes())
            first.write_bytes(b"value = 2\n")
            self.assertNotEqual(before, run_multibench.source_hashes())

    def test_source_hashes_include_nested_vendor_runtime_and_rsa_rewards(self):
        runtime = self.root / "rlm" / "rlm" / "core" / "runtime.py"
        reward = self.root / "RSA" / "rewards" / "scoring.py"
        runtime.parent.mkdir(parents=True)
        reward.parent.mkdir(parents=True)
        runtime.write_bytes(b"pass\n")
        reward.write_bytes(b"def score(): return 1\n")
        with patch.object(run_multibench, "ROOT", self.root):
            hashes = run_multibench.source_hashes()
            self.assertEqual(set(hashes), {str(runtime.relative_to(self.root)), str(reward.relative_to(self.root))})
            runtime.write_bytes(b"changed = True\n")
            self.assertNotEqual(hashes, run_multibench.source_hashes())

    def test_source_drift_is_rejected_during_a_frozen_run(self):
        manifest = {"source_sha256": {"src/task.py": "original"}}
        with patch.object(run_multibench, "source_hashes", return_value=manifest["source_sha256"]):
            run_multibench.verify_frozen_sources(manifest)
        for changed in ({"src/task.py": "modified"}, {},
                        {"src/task.py": "original", "src/new.py": "new"}):
            with self.subTest(changed=changed), patch.object(
                    run_multibench, "source_hashes", return_value=changed), self.assertRaisesRegex(
                        RuntimeError, "Source changed during frozen run"):
                run_multibench.verify_frozen_sources(manifest)

    def test_dry_run_checks_frozen_data_without_launching_or_writing(self):
        data = self.root / "data"
        data.mkdir()
        dataset = data / "multibench_dev.json"
        dataset.write_text(json.dumps(self.rows), encoding="utf-8")
        (data / "multibench_manifest.json").write_text(json.dumps({
            "dev_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest()}), encoding="utf-8")
        output = self.root / "output"
        stdout = io.StringIO()
        argv = ["run_multibench", "--split", "dev", "--dry-run", "--output-root", str(output)]
        with patch.object(run_multibench, "ROOT", self.root), patch("sys.argv", argv), \
                patch.object(run_multibench.subprocess, "run") as process, \
                patch.object(run_multibench.subprocess, "Popen") as proxy, contextlib.redirect_stdout(stdout):
            run_multibench.main()
        plan = json.loads(stdout.getvalue())
        self.assertEqual(plan["examples"], 2)
        self.assertEqual(plan["minimum_upstream_calls"], 22)
        self.assertFalse(output.exists())
        process.assert_not_called()
        proxy.assert_not_called()

    def test_explicit_method_order_is_reported_and_duplicate_methods_rejected(self):
        order = ["combined", "baseline_rlm", "baseline_rsa_long_context"]
        stdout = io.StringIO()
        argv = ["run_multibench", "--dry-run", "--method-order", *order]
        with patch("sys.argv", argv), contextlib.redirect_stdout(stdout):
            run_multibench.main()
        self.assertEqual(json.loads(stdout.getvalue())["method_order"], order)
        with patch("sys.argv", ["run_multibench", "--dry-run", "--method-order",
                                "combined", "combined", "baseline_rlm"]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            run_multibench.main()

    def test_run_ids_cannot_escape_output_root(self):
        for run_id in ("..", "../escape", "C:/escape"):
            with self.subTest(run_id=run_id), patch("sys.argv", ["run_multibench", "--dry-run", "--run-id", run_id]), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run_multibench.main()

    def test_dry_run_rejects_dataset_modified_after_freezing(self):
        data = self.root / "data"
        data.mkdir()
        (data / "multibench_dev.json").write_text(json.dumps(self.rows), encoding="utf-8")
        (data / "multibench_manifest.json").write_text(json.dumps({"dev_sha256": "stale"}), encoding="utf-8")
        with patch.object(run_multibench, "ROOT", self.root), patch("sys.argv", ["run_multibench", "--dry-run"]), \
                self.assertRaisesRegex(ValueError, "frozen"):
            run_multibench.main()

    def test_each_condition_reads_frozen_snapshot_despite_original_dataset_change(self):
        data = self.root / "data"
        data.mkdir()
        dataset = data / "multibench_dev.json"
        dataset.write_text(json.dumps(self.rows), encoding="utf-8")
        payload = dataset.read_bytes()
        fingerprint = hashlib.sha256(payload).hexdigest()
        (data / "multibench_manifest.json").write_text(json.dumps({"dev_sha256": fingerprint}), encoding="utf-8")
        output = self.root / "output"
        commands = {"baseline_rlm": ["experiments.run_baseline_rlm"],
                    "baseline_rsa_long_context": ["experiments.run_baseline_rsa", "--benchmark", "long_context"]}
        observed = []

        def fake_run(command, **kwargs):
            env = kwargs["env"]
            input_path = Path(env["SNIAH_BENCHMARK_PATH"])
            observed.append((input_path, input_path.read_bytes()))
            self.assertNotEqual(input_path, dataset)
            condition = list(commands)[len(observed) - 1]
            result = copy.deepcopy(self.run)
            result["condition"] = condition
            result["run_config"]["benchmark_sha256"] = fingerprint
            destination = Path(env["RESULTS_METRICS_DIR"]) / f"{condition}_2026-11-15.json"
            destination.write_text(json.dumps(result), encoding="utf-8")
            dataset.write_text("[]", encoding="utf-8")

        argv = ["run_multibench", "--split", "dev", "--run-id", "snapshot-test", "--output-root", str(output)]
        with patch.object(run_multibench, "ROOT", self.root), patch.object(run_multibench, "COMMANDS", commands), \
                patch("sys.argv", argv), patch.object(run_multibench.subprocess, "run", side_effect=fake_run), \
                contextlib.redirect_stdout(io.StringIO()):
            run_multibench.main()
        self.assertEqual(len(observed), 2)
        self.assertEqual(observed[0], observed[1])
        self.assertEqual(observed[0][1], payload)
        manifest_path = output / "metrics" / "multibench_dev" / "snapshot-test" / "run_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "complete")
        self.assertEqual(Path(manifest["dataset_snapshot"]), observed[0][0])


if __name__ == "__main__":
    unittest.main()
