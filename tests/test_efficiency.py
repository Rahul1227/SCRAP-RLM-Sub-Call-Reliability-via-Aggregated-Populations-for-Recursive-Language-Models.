import copy
import unittest

from src.efficiency import build_efficiency_report


def fixture():
    conditions = ("baseline_rlm", "baseline_rsa_long_context", "combined")
    runs, rows = [], []
    for condition in conditions:
        usage = {"model": {"total_calls": 2, "total_input_tokens": 200, "total_output_tokens": 20}}
        examples = [{"id": str(i)} for i in range(2)]
        if condition == "combined":
            usage["model-via-aggregator"] = {"total_calls": 2, "total_input_tokens": 800, "total_output_tokens": 80}
        elif condition == "baseline_rsa_long_context":
            usage["model"]["total_calls"] = 8
            for example in examples:
                example["completions"] = [{"physical_attempts": 2}, {"physical_attempts": 1},
                                           {"physical_attempts": 1}, {"physical_attempts": 1}]
        summary = {"tokens": {"model_usage_summaries": usage}}
        if condition == "combined":
            summary["proxy"] = {"physical_attempts": 10, "logical_calls_including_failed": 8,
                                "reported_prompt_tokens": 800, "reported_completion_tokens": 80}
        runs.append({"condition": condition, "examples": examples, "summary": summary})
        rows.extend({"condition": condition, "id": str(i), "strict_correct": condition == "combined" or i == 0,
                     "elapsed_seconds": (i + 1) * (2 if condition == "combined" else 1)} for i in range(2))
    return runs, rows


class EfficiencyTests(unittest.TestCase):
    def test_latency_tokens_calls_and_retry_scopes(self):
        report = build_efficiency_report(*fixture())
        combined = report["methods"]["combined"]
        self.assertEqual(combined["total_item_seconds"], 6)
        self.assertEqual(combined["mean_elapsed_seconds"], 3)
        self.assertEqual(combined["p50_elapsed_seconds"], 3)
        self.assertAlmostEqual(combined["p95_elapsed_seconds"], 3.9)
        self.assertEqual(combined["recorded_total_tokens"], 1100)
        self.assertEqual(combined["recorded_client_calls"], 4)
        self.assertEqual(combined["recorded_logical_upstream_calls"], 10)
        self.assertEqual(combined["recorded_upstream_attempts"], 12)
        self.assertEqual(combined["recorded_retry_attempts"], 2)
        self.assertEqual(combined["upstream_attempts_per_correct"], 6)
        self.assertEqual(report["methods"]["baseline_rsa_long_context"]["recorded_upstream_attempts"], 10)
        self.assertIsNone(report["methods"]["baseline_rlm"]["recorded_retry_attempts"])

    def test_unknown_cost_and_explicit_uniform_rates(self):
        self.assertIsNone(build_efficiency_report(*fixture())["methods"]["combined"]["estimated_recorded_usd"])
        report = build_efficiency_report(*fixture(), input_usd_per_million=1, output_usd_per_million=2)
        self.assertAlmostEqual(report["methods"]["combined"]["estimated_recorded_usd"], .0012)
        for rates in ((None, 1), (1, None), (-1, 1), (float("nan"), 1), (1, float("inf")), (True, 1)):
            with self.subTest(rates=rates), self.assertRaises(ValueError):
                build_efficiency_report(*fixture(), input_usd_per_million=rates[0], output_usd_per_million=rates[1])
        report = build_efficiency_report(*fixture(), input_usd_per_million=0, output_usd_per_million=0)
        self.assertEqual(report["methods"]["combined"]["estimated_recorded_usd"], 0)

    def test_paired_incremental_resources_and_pareto(self):
        report = build_efficiency_report(*fixture())
        delta = report["paired_combined_deltas"]["combined_vs_baseline_rlm"]
        self.assertEqual(delta["additional_correct"], 1)
        self.assertEqual(delta["accuracy_delta"], .5)
        self.assertEqual(delta["mean_paired_latency_delta_seconds"], 1.5)
        self.assertEqual(delta["total_item_seconds_per_additional_correct"], 3)
        self.assertEqual(delta["recorded_upstream_attempts_per_additional_correct"], 10)
        self.assertEqual(report["quality_resource_pareto_methods"]["recorded_upstream_attempts"], ["baseline_rlm", "combined"])
        self.assertIsNone(report["quality_resource_pareto_methods"]["estimated_recorded_usd"])

    def test_zero_correct_and_no_gain_have_undefined_per_correct(self):
        runs, rows = fixture()
        for row in rows:
            row["strict_correct"] = False
        report = build_efficiency_report(runs, rows)
        self.assertIsNone(report["methods"]["combined"]["tokens_per_correct"])
        delta = report["paired_combined_deltas"]["combined_vs_baseline_rlm"]
        self.assertIsNone(delta["total_item_seconds_per_additional_correct"])

    def test_missing_nonfinite_partial_usage_is_unknown(self):
        runs, rows = fixture()
        rows[0]["elapsed_seconds"] = float("nan")
        del runs[0]["summary"]["tokens"]["model_usage_summaries"]["model"]["total_input_tokens"]
        report = build_efficiency_report(runs, rows)
        method = report["methods"]["baseline_rlm"]
        self.assertEqual(method["latency_available_items"], 1)
        for key in ("total_item_seconds", "mean_elapsed_seconds", "p50_elapsed_seconds", "p95_elapsed_seconds",
                    "recorded_total_tokens", "tokens_per_correct"):
            self.assertIsNone(method[key], key)
        self.assertIsNone(report["paired_combined_deltas"]["combined_vs_baseline_rlm"]["mean_paired_latency_delta_seconds"])
        self.assertIsNone(report["quality_resource_pareto_methods"]["recorded_total_tokens"])

    def test_missing_attempt_telemetry_does_not_become_zero_or_success_count(self):
        runs, rows = fixture()
        runs[2]["summary"]["proxy"] = {"upstream_calls": 8}
        del runs[1]["examples"][0]["completions"][0]["physical_attempts"]
        report = build_efficiency_report(runs, rows)
        for condition in ("combined", "baseline_rsa_long_context"):
            self.assertIsNone(report["methods"][condition]["recorded_upstream_attempts"])
            self.assertIsNone(report["methods"][condition]["recorded_retry_attempts"])

    def test_invalid_pairing_duplicate_and_nonboolean_scoring_rejected(self):
        runs, rows = fixture()
        bad_cases = []
        bad = copy.deepcopy(rows)
        bad[0]["strict_correct"] = 1
        bad_cases.append((runs, bad))
        bad_cases.append((runs, rows[:-1]))
        bad_cases.append((runs + [runs[0]], rows))
        bad = copy.deepcopy(rows)
        bad[0]["id"] = "1"
        bad_cases.append((runs, bad))
        for bad_runs, bad_rows in bad_cases:
            with self.assertRaises(ValueError):
                build_efficiency_report(bad_runs, bad_rows)

    def test_impossible_negative_retry_overhead_rejected(self):
        runs, rows = fixture()
        runs[2]["summary"]["proxy"]["physical_attempts"] = 1
        with self.assertRaises(ValueError):
            build_efficiency_report(runs, rows)


if __name__ == "__main__":
    unittest.main()
