import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from experiments.analyze_efficiency import main
from tests.test_multibench_analysis import fixture


class AnalyzeEfficiencyTests(unittest.TestCase):
    def prepare(self, directory):
        dataset, runs = fixture()
        dataset_path = directory / "dataset.json"
        dataset_path.write_text(json.dumps(dataset), encoding="utf-8")
        sha = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
        selected = {}
        for run in runs:
            run["run_config"]["benchmark_sha256"] = sha
            path = directory / (run["condition"] + ".json")
            path.write_text(json.dumps(run), encoding="utf-8")
            selected[run["condition"]] = path.name
        manifest = directory / "run_manifest.json"
        manifest.write_text(json.dumps({"runs": selected}), encoding="utf-8")
        output = directory / "output"
        return ["--dataset", str(dataset_path), "--run-manifest", str(manifest), "--output-dir", str(output)], output

    def test_outputs_have_pricing_formula_hashes_and_png(self):
        with tempfile.TemporaryDirectory() as temporary:
            args, output = self.prepare(Path(temporary))
            report = main(args + ["--input-usd-per-million", "1", "--output-usd-per-million", "2"])
            self.assertEqual((output / "efficiency.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            saved = json.loads((output / "efficiency.json").read_text(encoding="utf-8"))
            self.assertEqual(saved, report)
            self.assertEqual(len(saved["provenance"]["selected_runs"]), 3)
            self.assertEqual(len(saved["provenance"]["implementation"]), 4)
            self.assertTrue(all(len(row["sha256"]) == 64 for row in saved["provenance"]["implementation"]))
            self.assertAlmostEqual(saved["methods"]["combined"]["estimated_recorded_usd"], .0024)
            markdown = (output / "report.md").read_text(encoding="utf-8")
            self.assertIn("does not establish superiority", markdown)
            self.assertIn("1,000,000", markdown)
            self.assertNotIn("api_key", json.dumps(saved).lower())
            self.assertIn("configuration_coverage_notes", saved)
            self.assertIn("posthoc_ordered_list_diagnostic", saved)
            self.assertIn("post-hoc", markdown)

    def test_half_prices_rejected_before_outputs(self):
        for flag in ("--input-usd-per-million", "--output-usd-per-million"):
            with tempfile.TemporaryDirectory() as temporary:
                args, output = self.prepare(Path(temporary))
                with self.assertRaises(ValueError):
                    main(args + [flag, "1"])
                self.assertFalse(output.exists())

    def test_omitted_prices_unknown_and_inputs_untouched(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            args, output = self.prepare(directory)
            before = {path.name: path.read_bytes() for path in directory.glob("*.json")}
            report = main(args)
            self.assertIsNone(report["methods"]["combined"]["estimated_recorded_usd"])
            self.assertIn("USD is unknown", (output / "report.md").read_text(encoding="utf-8"))
            self.assertEqual(before, {path.name: path.read_bytes() for path in directory.glob("*.json")})

    def test_source_collision_rejected_without_overwrite(self):
        for name in ("efficiency.json", "report.md"):
            with tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                args, output = self.prepare(directory)
                source = directory / "dataset.json"
                collision = directory / name
                source.rename(collision)
                before = collision.read_bytes()
                args[1] = str(collision)
                args[-1] = str(directory)
                with self.assertRaisesRegex(ValueError, "Output files must differ"):
                    main(args)
                self.assertEqual(collision.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
