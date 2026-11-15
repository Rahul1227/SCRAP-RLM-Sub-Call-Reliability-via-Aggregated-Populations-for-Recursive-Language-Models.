import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments import analyze_multibench

from experiments.analyze_multibench import (
    CONDITIONS, build_analysis, create_figures, holm_adjust, select_runs,
    ordered_list_exact, wilson_interval, write_artifacts,
)


def fixture():
    dataset = [
        {"id": f"item_{index}", "question": f"Which value for {index}?", "answer": f"value{index}",
         "answer_aliases": [f"value{index}"], "dataset_family": "single_needle" if index < 2 else "aggregation",
         "context_words": 150 + 100 * (index % 2), "nominal_context_words": 160 if index % 2 == 0 else 360,
         "depth_fraction": 0.1 if index % 2 == 0 else 0.9, "difficulty": "easy"}
        for index in range(4)
    ]
    runs = []
    for condition in CONDITIONS:
        rows = []
        for index, source in enumerate(dataset):
            row = {"id": source["id"], "question": source["question"], "answer": source["answer"],
                   "answer_aliases": source["answer_aliases"], "prediction": source["answer"],
                   "rlm_subcalls": 1, "elapsed_seconds": index + 1,
                   "usage": {"model_usage_summaries": {"test-model": {"total_calls": 1,
                             "total_input_tokens": 100, "total_output_tokens": 10}}}}
            if condition != "combined" and index in (1, 3):
                row["prediction"] = "incorrect"
            rows.append(row)
        models = {"test-model": {"total_calls": 4, "total_input_tokens": 400, "total_output_tokens": 40}}
        if condition == "combined":
            models["test-model-via-aggregator"] = {"total_calls": 4, "total_input_tokens": 1600,
                                                   "total_output_tokens": 160}
        run = {"condition": condition, "examples": rows,
               "run_config": {"provider": "test", "model": "test-model", "benchmark_sha256": "test-hash",
                              "max_completion_tokens": 1000, "max_input_characters": 16000,
                              "scoring_version": "qa-alias-exact-f1-v1"},
               "summary": {"accuracy": 1, "tokens": {"model_usage_summaries": models}}}
        if condition == "combined":
            run["summary"]["proxy"] = {"requests": 4, "upstream_calls": 16, "physical_attempts": 18,
                                         "reported_prompt_tokens": 1600, "reported_completion_tokens": 160}
        runs.append(run)
    return dataset, runs


def list_fixture():
    dataset, runs = fixture()
    answer = "V123456, V234567, V345678"
    dataset[0].update(dataset_family="multi_needle", answer=answer, answer_aliases=[answer])
    for run in runs:
        run["examples"][0].update(answer=answer, answer_aliases=[answer], prediction=answer.replace(", ", ","))
    return dataset, runs


class MultiBenchmarkAnalysisTests(unittest.TestCase):
    def test_posthoc_ordered_lists_tolerate_spacing_and_case_with_blind_wrappers(self):
        expected = ["V123456, V234567, V345678"]
        for prediction in ("V123456,V234567,V345678", "v123456 , V234567,  v345678", "V123456,\nV234567,\tV345678",
                           "V123456\u00a0,\u202fV234567,\u2009V345678",
                           "Final answer: V123456,V234567,V345678", "Answer: V123456, V234567, V345678",
                           "**Final answer:** V123456,V234567,V345678", r"\boxed{V123456,V234567,V345678}"):
            with self.subTest(prediction=prediction):
                self.assertTrue(ordered_list_exact(prediction, expected))

    def test_posthoc_ordered_lists_reject_wrong_order_digits_counts_prose_and_negation(self):
        expected = ["V123456, V234567, V345678"]
        for prediction in ("V234567,V123456,V345678", "V123455,V234567,V345678", "V12345,V234567,V345678",
                           "V123456,V234567", "V123456,V234567,V345678,V456789", "V123456;V234567;V345678",
                           "V123456，V234567，V345678", "V１２３４５６,V234567,V345678", "V123456,V234567,V345678 extra",
                           "Not V123456,V234567,V345678", "The seals are V123456,V234567,V345678",
                           "Not Answer: V123456,V234567,V345678", "Answer: no\nFinal answer: V123456,V234567,V345678",
                           r"No: \boxed{V123456,V234567,V345678}", "[V123456,V234567,V345678]", ""):
            with self.subTest(prediction=prediction):
                self.assertFalse(ordered_list_exact(prediction, expected))
        with self.assertRaises(ValueError):
            ordered_list_exact("V123456,V234567,V345678", ["V123456,V234567"])

    def test_posthoc_diagnostic_does_not_replace_primary_stats_and_retains_failures(self):
        dataset, runs = list_fixture()
        report, rows = build_analysis(dataset, runs)
        diagnostic = report["posthoc_ordered_list_diagnostic"]
        self.assertEqual(diagnostic["status"], "post_hoc_exploratory_not_predeclared_primary")
        for condition in CONDITIONS:
            value = diagnostic["methods"][condition]
            self.assertEqual(value["primary_multi_exact_match"], 0)
            self.assertEqual(value["ordered_list_exact_match"], 1)
            self.assertEqual(value["promoted_item_ids"], ["item_0"])
            self.assertEqual(value["secondary_task_aware_correct"], report["methods"][condition]["correct"] + 1)
        self.assertEqual(report["methods"]["combined"]["correct"], 3)
        self.assertEqual(report["paired_comparisons"]["overall:combined_vs_baseline_rlm"]["wins"], 2)
        self.assertTrue(rows[0]["ordered_list_correct"])
        self.assertIsNone(rows[1]["ordered_list_correct"])
        runs[0]["examples"][0].update(execution_failed=True)
        report, rows = build_analysis(dataset, runs)
        self.assertFalse(rows[0]["ordered_list_correct"])
        self.assertEqual(report["posthoc_ordered_list_diagnostic"]["methods"]["baseline_rlm"]["ordered_list_exact_match"], 0)

    def test_posthoc_order_metric_does_not_use_bag_of_words_f1(self):
        dataset, runs = list_fixture()
        runs[2]["examples"][0]["prediction"] = "V234567, V123456, V345678"
        report, rows = build_analysis(dataset, runs)
        row = next(row for row in rows if row["condition"] == "combined" and row["id"] == "item_0")
        self.assertEqual(row["token_f1"], 1)
        self.assertFalse(row["strict_correct"])
        self.assertFalse(row["ordered_list_correct"])
        self.assertEqual(report["posthoc_ordered_list_diagnostic"]["methods"]["combined"]["ordered_list_correct"], 0)

    def test_posthoc_diagnostic_exports_separate_eighth_figure_and_table(self):
        report, rows = build_analysis(*list_fixture())
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            figures = create_figures(report, rows, directory)
            write_artifacts(report, rows, directory, figures)
            self.assertEqual(len(figures), 8)
            self.assertEqual(figures[-1], "08_posthoc_ordered_list_diagnostic.png")
            self.assertEqual((directory / figures[-1]).read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            markdown = (directory / "analysis.md").read_text(encoding="utf-8")
            self.assertIn("Post-hoc ordered-list diagnostic", markdown)
            self.assertIn("no new significance tests", markdown)

    def test_wilson_known_interval_and_invalid_counts(self):
        low, high = wilson_interval(5, 10)
        self.assertAlmostEqual(low, 0.236593, places=5)
        self.assertAlmostEqual(high, 0.763407, places=5)
        self.assertAlmostEqual(wilson_interval(0, 6)[0], 0)
        self.assertAlmostEqual(wilson_interval(6, 6)[1], 1)
        for correct, count in ((0, 0), (-1, 10), (11, 10)):
            with self.assertRaises(ValueError):
                wilson_interval(correct, count)

    def test_holm_handles_unsorted_ties_and_monotonicity(self):
        result = holm_adjust({"last": 0.8, "first": 0.01, "tie": 0.01, "middle": 0.03})
        self.assertEqual(result, {"first": 0.04, "tie": 0.04, "middle": 0.06, "last": 0.8})
        self.assertEqual(holm_adjust({"only": 1}), {"only": 1})

    def test_paired_stats_and_all_cells_are_observed(self):
        report, rows = build_analysis(*fixture(), "test-hash")
        paired = report["paired_comparisons"]["overall:combined_vs_baseline_rlm"]
        self.assertEqual((paired["wins"], paired["losses"], paired["ties"]), (2, 0, 2))
        self.assertEqual(paired["paired_exact_p_value_two_sided"], 0.5)
        self.assertEqual(paired["holm_adjusted_p_value"], 1)
        self.assertEqual(report["holm_hypothesis_count"], 6)
        self.assertEqual(len(rows), 12)
        depth_length = [cell for cell in report["cells"] if cell["dimensions"] == ["nominal_context_words", "depth_fraction"]]
        self.assertEqual(len(depth_length), 6)
        self.assertTrue(all(cell["num_examples"] == 2 for cell in depth_length))

    def test_failed_execution_stays_in_denominator_and_cannot_be_correct(self):
        dataset, runs = fixture()
        runs[2]["examples"][0]["execution_failed"] = True
        report, rows = build_analysis(dataset, runs)
        self.assertEqual(report["methods"]["combined"]["num_examples"], 4)
        self.assertEqual(report["methods"]["combined"]["correct"], 3)
        self.assertEqual(report["methods"]["combined"]["failures"], 1)
        failed = next(row for row in rows if row["condition"] == "combined" and row["id"] == "item_0")
        self.assertEqual(failed["token_f1"], 0)
        paired = report["paired_comparisons"]["overall:combined_vs_baseline_rlm"]
        self.assertEqual((paired["wins"], paired["losses"], paired["ties"]), (2, 1, 1))
        self.assertEqual(paired["accuracy_delta"], 0.25)
        family = report["paired_comparisons"]["single_needle:combined_vs_baseline_rlm"]
        self.assertEqual((family["wins"], family["losses"], family["ties"]), (1, 1, 0))

    def test_every_failure_flag_overrides_stale_saved_scores_in_paired_tests(self):
        for field, value in (("execution_failed", True), ("error_type", "TimeoutError"), ("extraction_failed", True)):
            dataset, runs = fixture()
            failed = runs[2]["examples"][0]
            failed.update({field: value, "strict_correct": True, "token_f1": 1.0})
            report, _ = build_analysis(dataset, runs)
            with self.subTest(failure_field=field):
                self.assertEqual(report["methods"]["combined"]["correct"], 3)
                paired = report["paired_comparisons"]["overall:combined_vs_baseline_rlm"]
                self.assertEqual((paired["wins"], paired["losses"], paired["ties"]), (2, 1, 1))
                self.assertEqual(paired["paired_exact_p_value_two_sided"], 1)

    def test_measured_depth_preserves_zero_prefers_actual_and_never_uses_assigned_target(self):
        dataset, runs = fixture()
        dataset[0]["measured_depth_fraction"] = 0
        dataset[1].update(actual_depth_fraction=0.62, measured_depth_fraction=0.8)
        dataset[2].update(actual_depth_fraction=None, measured_depth_fraction=0.17)
        _, rows = build_analysis(dataset, runs)
        self.assertEqual([row["actual_depth_fraction"] for row in rows[:4]], [0, 0.62, 0.17, None])
        self.assertEqual([row["measured_depth_source_field"] for row in rows[:4]],
                         ["measured_depth_fraction", "actual_depth_fraction", "measured_depth_fraction", None])
        for invalid in (-0.01, 1.01, float("nan"), float("inf"), "0.5"):
            dataset[0]["measured_depth_fraction"] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "measured evidence depth"):
                build_analysis(dataset, runs)

    def test_resource_accounting_replaces_proxy_calls_without_double_tokens(self):
        report, rows = build_analysis(*fixture())
        combined = report["methods"]["combined"]
        self.assertEqual(combined["recorded_upstream_calls"], 22)  # 4 roots + 18 proxy attempts
        self.assertEqual(combined["recorded_total_tokens"], 2200)  # proxy tokens already in model usage
        self.assertEqual(rows[0]["recorded_prompt_tokens"], 100)
        dataset, runs = fixture()
        runs[0]["examples"][0].pop("usage")
        _, rows = build_analysis(dataset, runs)
        self.assertIsNone(rows[0]["recorded_prompt_tokens"])

    def test_rejects_mismatched_partial_stale_and_missing_fingerprints(self):
        for change in ("partial", "order", "question", "aliases", "hash", "model", "bound", "missing", "latency"):
            dataset, runs = fixture()
            if change == "partial":
                for run in runs:
                    run["examples"].pop()
            elif change == "order":
                runs[1]["examples"].reverse()
            elif change == "question":
                dataset[0]["question"] = "Changed source"
            elif change == "aliases":
                dataset[0]["answer_aliases"] = ["different"]
            elif change == "hash":
                for run in runs:
                    run["run_config"]["benchmark_sha256"] = "old"
            elif change == "model":
                runs[1]["run_config"]["model"] = "other-model"
            elif change == "bound":
                runs[1]["run_config"]["max_request_token_bound"] = 8000
            elif change == "missing":
                for run in runs:
                    run["run_config"].pop("provider")
            else:
                runs[0]["examples"][0]["elapsed_seconds"] = float("nan")
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_analysis(dataset, runs, "test-hash")

    def test_selection_requires_exact_files_or_manifest(self):
        _, runs = fixture()
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            selected = {}
            for run in runs:
                path = directory / f"{run['condition']}_one.json"
                path.write_text(json.dumps(run), encoding="utf-8")
                selected[run["condition"]] = str(path)
            self.assertEqual(len(select_runs(directory)[0]), 3)
            duplicate = directory / "combined_two.json"
            duplicate.write_text(json.dumps(runs[-1]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exactly one"):
                select_runs(directory)
            manifest = directory / "run_manifest.json"
            manifest.write_text(json.dumps({"runs": selected}), encoding="utf-8")
            loaded, paths = select_runs(directory, manifest)
            self.assertEqual([run["condition"] for run in loaded], list(CONDITIONS))
            self.assertEqual(paths[-1].name, "combined_one.json")

    def test_exports_pngs_and_machine_readable_artifacts(self):
        report, rows = build_analysis(*fixture())
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            figures = create_figures(report, rows, directory)
            write_artifacts(report, rows, directory, figures)
            self.assertEqual(len(figures), 7)
            for figure in figures:
                self.assertEqual((directory / figure).read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            saved = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["num_examples"], 4)
            self.assertEqual(len((directory / "per_item.csv").read_text(encoding="utf-8").splitlines()), 13)
            self.assertIn("Holm", (directory / "analysis.md").read_text(encoding="utf-8"))

    def test_cli_exports_public_manifest_and_current_analysis_hash(self):
        dataset, runs = fixture()
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            dataset_path = directory / "dataset.json"
            dataset_path.write_text(json.dumps(dataset), encoding="utf-8")
            dataset_hash = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
            selected = {}
            for run in runs:
                run["run_config"]["benchmark_sha256"] = dataset_hash
                path = directory / f"{run['condition']}_one.json"
                path.write_text(json.dumps(run), encoding="utf-8")
                selected[run["condition"]] = str(path)
            manifest = {"runs": selected, "status": "complete", "run_id": "fixture", "split": "eval",
                        "dataset_sha256": dataset_hash, "source_sha256": {"src/example.py": "a" * 64},
                        "profile": {"MODEL_PROVIDER": "test", "MODEL_MAX_REQUEST_TOKEN_BOUND": "7600",
                                    "GROQ_API_KEY": "secret-profile-value"},
                        "started_at": "2026-11-15T00:00:00+00:00", "completed_at": "2026-11-15T00:01:00+00:00",
                        "GROQ_API_KEY": "secret-top-level-value", "private_note": "secret-private-note"}
            manifest_path = directory / "run_manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            output = directory / "analysis"
            with patch("sys.argv", ["analyze_multibench", "--dataset", str(dataset_path),
                                     "--run-manifest", str(manifest_path), "--output-dir", str(output)]), \
                 patch.object(analyze_multibench, "create_figures", return_value=[]), patch("builtins.print"):
                analyze_multibench.main()
            raw = (output / "summary.json").read_text(encoding="utf-8")
            exported = json.loads(raw)
            public = exported["run_manifest"]
            self.assertEqual(public["source_sha256"], manifest["source_sha256"])
            self.assertEqual(public["profile"], {"MODEL_PROVIDER": "test", "MODEL_MAX_REQUEST_TOKEN_BOUND": "7600"})
            self.assertEqual(public["status"], "complete")
            self.assertEqual(public["run_id"], "fixture")
            self.assertEqual(public["split"], "eval")
            self.assertEqual(public["dataset_sha256"], dataset_hash)
            self.assertEqual(public["started_at"], manifest["started_at"])
            self.assertEqual(public["completed_at"], manifest["completed_at"])
            self.assertEqual(public["sha256"], hashlib.sha256(manifest_path.read_bytes()).hexdigest())
            self.assertEqual(public["path"], str(manifest_path))
            self.assertEqual(exported["analysis_code_sha256"],
                             hashlib.sha256(Path(analyze_multibench.__file__).read_bytes()).hexdigest())
            self.assertNotIn("secret-", raw)
            self.assertNotIn("GROQ_API_KEY", raw)


if __name__ == "__main__":
    unittest.main()
