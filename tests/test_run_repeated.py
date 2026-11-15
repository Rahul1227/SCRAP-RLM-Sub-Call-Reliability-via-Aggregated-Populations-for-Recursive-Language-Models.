import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from experiments import run_repeated
from src.multibench import digest


class RepeatedRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        data = self.root / "data"
        data.mkdir()
        self.rows = [{"id": "one", "split": "dev"}]
        dataset = data / "multibench_dev.json"
        dataset.write_text(json.dumps(self.rows), encoding="utf-8")
        self.fingerprint = digest(dataset.read_bytes())
        (data / "multibench_manifest.json").write_text(json.dumps({"dev_sha256": self.fingerprint}), encoding="utf-8")
        self.output = self.root / "results"
        self.root_patch = patch.object(run_repeated, "ROOT", self.root)
        self.hash_patch = patch.object(run_repeated, "source_hashes", return_value={"source.py": "abc"})
        self.root_patch.start()
        self.hash_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.addCleanup(self.hash_patch.stop)

    def plan(self, repeats=6):
        return run_repeated.build_plan("dev", repeats, "series", self.output)

    def child(self, run, plan):
        path = Path(run["manifest"])
        path.parent.mkdir(parents=True)
        child = {"status": "complete", "dataset_sha256": self.fingerprint,
                 "source_sha256": plan["source_sha256"], "profile": plan["profile"],
                 "method_order": run["method_order"],
                 "runs": {condition: str(path.parent / (condition + ".json")) for condition in run_repeated.COMMANDS}}
        path.write_text(json.dumps(child), encoding="utf-8")
        return child

    def test_six_orders_cover_all_permutations_and_positions(self):
        plan = self.plan()
        orders = [run["method_order"] for run in plan["runs"]]
        self.assertEqual(len(set(map(tuple, orders))), 6)
        for position in range(3):
            for condition in run_repeated.COMMANDS:
                self.assertEqual(sum(order[position] == condition for order in orders), 2)
        self.assertTrue(plan["fully_counterbalanced"])
        self.assertFalse(self.plan(2)["fully_counterbalanced"])
        self.assertEqual(plan["minimum_upstream_calls"], 66)
        self.assertEqual(self.plan(), plan)
        self.assertFalse(self.output.exists())

    def test_cycle_repeats_and_ids_are_unique(self):
        runs = self.plan(12)["runs"]
        self.assertEqual(runs[0]["method_order"], runs[6]["method_order"])
        self.assertEqual(len(set(run["run_id"] for run in runs)), 12)

    def test_invalid_repeats_and_path_ids_rejected(self):
        for count, name in [(0, "okay"), (-1, "okay"), (1, "../escape"), (1, "a/b"), (1, "")]:
            with self.subTest(count=count, name=name), self.assertRaises(ValueError):
                run_repeated.build_plan("dev", count, name, self.output)

    def test_modified_data_rejected(self):
        (self.root / "data/multibench_dev.json").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "frozen"):
            self.plan()

    def test_cli_defaults_to_no_processes_or_writes(self):
        with patch("sys.argv", ["run_repeated", "--run-id", "dry", "--output-root", str(self.output)]), \
                patch.object(run_repeated.subprocess, "run") as process, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            run_repeated.main()
        self.assertEqual(json.loads(output.getvalue())["repeats"], 6)
        process.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_execution_saves_plan_before_first_request_and_verifies_children(self):
        plan = self.plan(2)
        observed = []

        def launch(command, **kwargs):
            run = plan["runs"][len(observed)]
            series = self.output / "metrics/repeated/series/series_manifest.json"
            saved = json.loads(series.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "running")
            self.assertEqual(saved["runs"][len(observed)]["status"], "running")
            self.assertEqual(command, run["command"])
            self.assertTrue(kwargs["check"])
            self.child(run, plan)
            observed.append(command)

        with patch.object(run_repeated.subprocess, "run", side_effect=launch), \
                patch.object(run_repeated, "verify_run") as verify:
            path = run_repeated.execute_plan(plan, self.output)
        self.assertEqual(len(observed), 2)
        self.assertEqual(verify.call_count, 6)
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], "complete")
        self.assertTrue(all(run["status"] == "complete" for run in saved["runs"]))

    def test_process_failure_stops_and_preserves_interruption(self):
        plan = self.plan(3)
        with patch.object(run_repeated.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "child")) as process:
            with self.assertRaises(subprocess.CalledProcessError):
                run_repeated.execute_plan(plan, self.output)
        self.assertEqual(process.call_count, 1)
        self.assertEqual(plan["status"], "interrupted")
        self.assertEqual([run["status"] for run in plan["runs"]], ["interrupted", "planned", "planned"])
        self.assertTrue((self.output / "metrics/repeated/series/series_manifest.json").exists())

    def test_existing_child_or_series_prevents_all_requests(self):
        plan = self.plan(1)
        Path(plan["runs"][0]["manifest"]).parent.mkdir(parents=True)
        with patch.object(run_repeated.subprocess, "run") as process, self.assertRaisesRegex(ValueError, "already exists"):
            run_repeated.execute_plan(plan, self.output)
        process.assert_not_called()

    def test_successful_exit_without_complete_matched_manifest_is_rejected(self):
        for field, replacement in [("status", "running"), ("dataset_sha256", "wrong"),
                                   ("source_sha256", {}), ("profile", {}), ("method_order", []), ("runs", {})]:
            with self.subTest(field=field):
                plan = self.plan(1)
                plan["run_id"] = "bad_" + field
                plan["runs"][0]["manifest"] = str(self.output / field / "run_manifest.json")

                def launch(*args, **kwargs):
                    child = self.child(plan["runs"][0], plan)
                    child[field] = replacement
                    Path(plan["runs"][0]["manifest"]).write_text(json.dumps(child), encoding="utf-8")

                with patch.object(run_repeated.subprocess, "run", side_effect=launch), \
                        self.assertRaisesRegex(ValueError, "differs"):
                    run_repeated.execute_plan(plan, self.output)
                self.assertEqual(plan["status"], "interrupted")

    def test_dataset_or_source_drift_before_execution_prevents_requests(self):
        plan = self.plan(1)
        with patch.object(run_repeated, "source_hashes", return_value={}), \
                patch.object(run_repeated.subprocess, "run") as process, self.assertRaisesRegex(ValueError, "Source changed"):
            run_repeated.execute_plan(copy.deepcopy(plan), self.output)
        process.assert_not_called()
        (self.root / "data/multibench_dev.json").write_text("[]", encoding="utf-8")
        with patch.object(run_repeated.subprocess, "run") as process, self.assertRaisesRegex(ValueError, "Dataset changed"):
            run_repeated.execute_plan(plan, self.output)
        process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
