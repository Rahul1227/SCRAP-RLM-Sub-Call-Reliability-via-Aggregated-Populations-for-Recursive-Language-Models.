import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from experiments import analyze_detailed as detailed
from experiments import analyze_multibench as quality
from tests.test_multibench_analysis import list_fixture


def resource_fixture():
    dataset, runs = list_fixture()
    for run in runs:
        for index, row in enumerate(run["examples"], 1):
            if run["condition"] == "baseline_rsa_long_context":
                row["completions"] = [{"physical_attempts": 2}, {"physical_attempts": 1}]
            else:
                row["direct_inference"] = {
                    "schema_version": "direct-inference-v1", "logical_calls": 1,
                    "physical_attempts": 2, "prompt_tokens": 200, "completion_tokens": 100}
            if run["condition"] == "combined":
                row.update(proxy_physical_attempts=index*5,
                           proxy_logical_calls_including_failed=index*4,
                           proxy_reported_prompt_tokens=index*400,
                           proxy_reported_completion_tokens=index*40,
                           proxy_elapsed_seconds=index*.5)
    return dataset, runs


class DetailedAnalysisTests(unittest.TestCase):
    def test_missing_resource_totals_export_as_unavailable(self):
        report, rows = quality.build_analysis(*list_fixture())
        report["methods"]["combined"]["recorded_total_tokens"] = None
        report["methods"]["combined"]["recorded_upstream_calls"] = None
        with tempfile.TemporaryDirectory() as temporary:
            quality.write_artifacts(report, rows, Path(temporary), [])
            self.assertIn("unavailable", (Path(temporary) / "analysis.md").read_text(encoding="utf-8"))

    def test_cumulative_proxy_delta_and_direct_retries_never_double_count(self):
        dataset, runs = resource_fixture()
        _, scored = quality.build_analysis(dataset, runs)
        rows = detailed.resource_rows(runs, scored, .15, .6)
        combined = [r for r in rows if r["condition"] == "combined"]
        for r in combined:
            self.assertEqual(r["prompt_tokens"], 600)
            self.assertEqual(r["completion_tokens"], 140)
            self.assertEqual(r["logical_upstream_calls"], 5)
            self.assertEqual(r["upstream_attempts"], 7)
            self.assertEqual(r["retry_attempts"], 2)
            self.assertAlmostEqual(r["estimated_usd"], .000174)
            self.assertEqual(r["proxy_elapsed_seconds"], .5)
        summary = detailed.summarize(combined)
        self.assertEqual(summary["prompt_tokens"], 2400)
        self.assertEqual(summary["upstream_attempts"], 28)
        self.assertAlmostEqual(summary["estimated_usd"], .000696)
        cells = detailed.grouped_rows(combined, "dataset_family")
        self.assertAlmostEqual(sum(c["estimated_usd"] for c in cells), summary["estimated_usd"])

    def test_historical_missing_and_decreasing_counters(self):
        dataset, runs = resource_fixture()
        _, scored = quality.build_analysis(dataset, runs)
        del runs[0]["examples"][0]["direct_inference"]
        rows = detailed.resource_rows(runs, scored, 0, 0)
        self.assertIsNone(rows[0]["retry_attempts"])
        self.assertEqual(rows[0]["estimated_usd"], 0)
        runs[2]["examples"][1]["proxy_physical_attempts"] = 0
        with self.assertRaisesRegex(ValueError, "decreased"):
            detailed.resource_rows(runs, scored, .15, .6)

    def test_missing_telemetry_and_zero_correct_are_unknown(self):
        dataset, runs = resource_fixture()
        _, scored = quality.build_analysis(dataset, runs)
        del runs[2]["examples"][0]["proxy_physical_attempts"]
        for row in scored:
            row["strict_correct"] = False
        rows = detailed.resource_rows(runs, scored, .15, .6)
        combined = [r for r in rows if r["condition"] == "combined"]
        self.assertIsNone(combined[0]["upstream_attempts"])
        self.assertIsNone(combined[1]["upstream_attempts"])
        summary = detailed.summarize(combined)
        self.assertIsNone(summary["upstream_attempts"])
        self.assertIsNone(summary["estimated_usd_per_correct"])
        for bad in (-1, float("nan"), True):
            with self.assertRaises(ValueError):
                detailed.resource_rows(runs, scored, bad, .6)

    def test_end_to_end_twenty_pngs_tables_and_provenance(self):
        dataset, runs = resource_fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data_path = root / "dataset.json"
            data_path.write_text(json.dumps(dataset), encoding="utf-8")
            sha = hashlib.sha256(data_path.read_bytes()).hexdigest()
            selected = {}
            for run in runs:
                run["run_config"]["benchmark_sha256"] = sha
                path = root / (run["condition"] + ".json")
                path.write_text(json.dumps(run), encoding="utf-8")
                selected[run["condition"]] = str(path)
            manifest = root / "run_manifest.json"
            manifest.write_text(json.dumps({"status":"complete", "run_id":"fixture", "runs":selected,
                "dataset_sha256":sha, "profile":{"GROQ_API_KEY":"must-not-export"}}), encoding="utf-8")
            output = root / "graphs"
            detailed.main(["--dataset",str(data_path),"--run-manifest",str(manifest),
                           "--output-dir",str(output),"--input-usd-per-million",".15",
                           "--output-usd-per-million",".6"])
            figures = list(output.glob("*.png"))
            self.assertEqual(len(figures), 20)
            for path in figures:
                self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            saved = (output / "summary.json").read_text(encoding="utf-8")
            self.assertNotIn("must-not-export", saved)
            report = json.loads(saved)
            self.assertEqual(report["resources"]["methods"]["combined"]["upstream_attempts"],28)
            self.assertEqual(report["methods"]["combined"]["recorded_upstream_calls"],28)
            self.assertEqual(len((output / "per_item.csv").read_text(encoding="utf-8").splitlines()),13)
            self.assertIn("input_cost_usd", (output / "per_item.csv").read_text(encoding="utf-8"))
            self.assertTrue((output / "detailed_analysis.md").is_file())
            self.assertIn("source_sha256", report["analysis_provenance"])


if __name__ == "__main__":
    unittest.main()
