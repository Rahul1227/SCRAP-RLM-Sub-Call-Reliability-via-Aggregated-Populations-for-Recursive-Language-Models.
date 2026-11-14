import copy
import json
import tempfile
import unittest
from pathlib import Path

from experiments.compare_runs import compare_runs
from experiments.plot_results import derive_metrics, generate_charts, load_evaluation, outcome_category, proxy_log_summary


def fixture_runs():
    runs = []
    for condition in ("baseline_rlm", "baseline_rsa_long_context", "combined"):
        runs.append({"condition": condition, "created_at": "2026-11-14T18:01:00",
                     "run_config": {}, "summary": {"accuracy": 0.5},
                     "examples": [{"id": "s_niah_real_short_10pct", "question": "Where?", "answer": "Paris",
                                   "prediction": "Paris", "elapsed_seconds": 1, "rlm_subcalls": 1},
                                  {"id": "s_niah_real_long_50pct", "question": "When?", "answer": "1996",
                                   "prediction": "Error: Internal Server Error", "elapsed_seconds": 3, "rlm_subcalls": 0}]})
    runs[2]["summary"]["proxy"] = {"requests": 2, "failures": 1, "upstream_calls": 4}
    return runs


class PlotResultsTests(unittest.TestCase):
    def test_output_errors_are_visible_without_execution_flags(self):
        self.assertEqual(outcome_category({"prediction": "Error: Internal Server Error"}, False), "Empty / code / error output")
        self.assertEqual(outcome_category({"prediction": "```repl\npass\n```"}, False), "Empty / code / error output")
        self.assertEqual(outcome_category({"prediction": "", "error_type": "APIStatusError"}, False), "Recorded execution error")

    def test_metrics_keep_failed_items_in_tier_denominators(self):
        runs = fixture_runs()
        data = derive_metrics(compare_runs(runs), runs)
        combined = data["methods"]["combined"]
        self.assertEqual(combined["tiers"]["long"], {"correct": 0, "count": 1})
        self.assertEqual(combined["outcomes"]["Empty / code / error output"], 1)
        self.assertEqual(combined["verification"]["None recorded"], 1)

    def test_load_validates_matching_sources_and_latency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runs = fixture_runs()
            paths = [root / f"{run['condition']}.json" for run in runs]
            report = compare_runs(runs)
            report["source_files"] = [str(path) for path in paths]
            comparison_path = root / "comparison.json"
            comparison_path.write_text(json.dumps(report), encoding="utf-8")
            for path, run in zip(paths, runs):
                path.write_text(json.dumps(run), encoding="utf-8")
            self.assertEqual(load_evaluation(comparison_path)[0]["num_examples"], 2)
            runs[0]["examples"][0]["elapsed_seconds"] = -1
            paths[0].write_text(json.dumps(runs[0]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "elapsed_seconds"):
                load_evaluation(comparison_path)
            runs[0] = copy.deepcopy(fixture_runs()[0])
            runs[0]["examples"][0]["id"] = "mismatched"
            paths[0].write_text(json.dumps(runs[0]), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_evaluation(comparison_path)

    def test_log_counts_exclude_history_and_traceback_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "proxy.log"
            path.write_text('\n'.join([
                '2026-09-01 18:00:05,000 INFO HTTP Request: POST https://api.groq.com/openai/v1/chat/completions "HTTP/1.1 429 Too Many Requests"',
                '2026-11-14 18:00:05,000 INFO HTTP Request: POST https://api.groq.com/openai/v1/chat/completions "HTTP/1.1 200 OK"',
                '2026-11-14 18:00:06,000 INFO HTTP Request: POST https://integrate.api.nvidia.com/v1/chat/completions "HTTP/1.1 410 Gone"',
                "2026-11-14 18:00:07,000 WARNING src.nim_client RateLimitError; retrying in 2 seconds",
                "2026-11-14 18:00:08,000 WARNING src.nim_client Backend is unavailable; switching immediately",
                "openai.APIStatusError: Error code: 410 - traceback duplicate",
                '2026-11-14 19:00:05,000 INFO HTTP Request: POST https://api.groq.com/openai/v1/chat/completions "HTTP/1.1 200 OK"',
            ]), encoding="utf-8")
            result = proxy_log_summary(path, Path("combined_2026-11-14_18-00-00.json"), fixture_runs()[2])
            self.assertEqual(result["http_statuses"], {"Groq": {"200": 1}, "NVIDIA NIM": {"410": 1}})
            self.assertEqual(result["events"], {"Retry warnings": 1, "Fallback switches": 1})
            self.assertEqual(proxy_log_summary(Path(directory) / "missing", Path("combined_2026-11-14_18-00-00.json"), fixture_runs()[2]), {})

    def test_generation_writes_png_only_and_removes_old_svg(self):
        runs = fixture_runs()
        data = derive_metrics(compare_runs(runs), runs)
        data["provider_http_statuses"] = {"Groq": {"200": 4, "413": 1}, "NVIDIA NIM": {"410": 1}}
        data["proxy_log_events"] = {"Retry warnings": 0, "Fallback switches": 1}
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "01_accuracy_and_f1.svg").write_text("old duplicate", encoding="utf-8")
            files = generate_charts(data, Path(directory))
            self.assertEqual(len(files), 8)
            self.assertTrue(all(filename.endswith(".png") for filename in files))
            self.assertEqual(list(Path(directory).glob("*.svg")), [])
            for filename in files:
                self.assertGreater((Path(directory) / filename).stat().st_size, 500)


if __name__ == "__main__":
    unittest.main()
