"""Validate opt-in frozen suites without provider requests or output mutation."""

import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from experiments import run_multibench
from experiments.run_combined import build_run_output
from src.multibench import digest
from src.task_scoring import SCORING_VERSION


class CustomSuiteRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dataset = self.root / "evaluation.json"
        self.construction = self.root / "construction.json"
        self.output = self.root / "outputs"
        self.rows = [{"id": "new_item", "split": "eval", "context": "Permit P7 is active.",
                      "context_sha256": digest(b"Permit P7 is active."),
                      "question": "Which permit is active?", "answer": "P7",
                      "answer_aliases": ["P7"], "answer_type": "identifier"}]
        self.freeze()

    def freeze(self):
        payload = json.dumps(self.rows).encode("utf-8")
        self.dataset.write_bytes(payload)
        self.construction.write_text(json.dumps({
            "eval_sha256": digest(payload), "primary_scoring": "task_specific_exact",
            "scoring_version": SCORING_VERSION}), encoding="utf-8")

    def invoke(self, extra=()):
        args = ["run_multibench", "--split", "eval", "--dataset", str(self.dataset),
                "--dataset-manifest", str(self.construction), "--suite-name", "challenge",
                "--run-id", "offline_check", "--output-root", str(self.output),
                "--dry-run", *extra]
        capture = io.StringIO()
        with patch.object(sys, "argv", args), patch.object(run_multibench, "source_hashes", return_value={}), \
                contextlib.redirect_stdout(capture), contextlib.redirect_stderr(io.StringIO()):
            run_multibench.main()
        return json.loads(capture.getvalue())

    def test_dry_run_uses_frozen_custom_namespace_without_creating_outputs(self):
        plan = self.invoke()
        self.assertEqual(plan["examples"], 1)
        self.assertEqual(plan["minimum_upstream_calls"], 11)
        self.assertIn("challenge_eval", plan["metrics"])
        self.assertFalse(self.output.exists())

    def test_changed_dataset_is_rejected_before_inference(self):
        self.dataset.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs from frozen"):
            self.invoke()
        self.assertFalse(self.output.exists())

    def test_typed_reference_is_validated_before_inference(self):
        self.rows[0].update(answer="P7 and P8", answer_aliases=["P7 and P8"])
        self.freeze()
        with self.assertRaisesRegex(ValueError, "syntax"):
            self.invoke()

    def test_frozen_scoring_version_mismatch_is_rejected(self):
        record = json.loads(self.construction.read_text(encoding="utf-8"))
        record["scoring_version"] = "unknown-future-version"
        self.construction.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "scoring version"):
            self.invoke()

    def test_duplicate_items_are_rejected(self):
        self.rows.append(copy.deepcopy(self.rows[0]))
        self.freeze()
        with self.assertRaisesRegex(ValueError, "duplicate item"):
            self.invoke()

    def test_incorrect_context_fingerprint_is_rejected(self):
        self.rows[0]["context_sha256"] = "incorrect"
        self.freeze()
        with self.assertRaisesRegex(ValueError, "context fingerprint"):
            self.invoke()

    def test_custom_output_namespace_cannot_escape_root_or_replace_original(self):
        for name in ("..", "../elsewhere", "a/b", "a\\b", "multibench", "bad name"):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                self.invoke(("--suite-name", name))

    def test_custom_preflight_requires_explicit_development_selection(self):
        with self.assertRaises(SystemExit):
            self.invoke(("--preflight-smoke",))

    def test_raw_result_retains_type_and_context_hash_without_oracle(self):
        example = {**self.rows[0], "oracle": {"secret": "not for model"}}
        run = build_run_output("baseline_rlm", [example], ["P7"], [{}], {},
                               [{"elapsed_seconds": 0.1}])
        row = run["examples"][0]
        self.assertEqual(row["answer_type"], "identifier")
        self.assertEqual(row["context_sha256"], example["context_sha256"])
        self.assertNotIn("oracle", row)


if __name__ == "__main__":
    unittest.main()
