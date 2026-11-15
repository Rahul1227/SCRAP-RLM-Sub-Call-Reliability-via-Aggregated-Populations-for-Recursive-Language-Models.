import copy
import unittest

from experiments.compare_runs import compare_runs


def matched_runs():
    return [
        {"condition": name, "run_config": {}, "summary": {"accuracy": 1.0},
         "examples": [{"id": "one", "question": "Where?", "answer": "Middle Rhine Valley",
                       "prediction": prediction, "rlm_subcalls": 1}]}
        for name, prediction in [
            ("baseline_rlm", "Middle Rhine Valley"),
            ("baseline_rsa_long_context", "Middle Rhine Valley"),
            ("combined", "Not Middle Rhine Valley"),
        ]
    ]


class CompareRunsTests(unittest.TestCase):
    def test_failed_gold_predictions_stay_incorrect(self):
        for flag in ("execution_failed", "error_type", "extraction_failed"):
            runs = matched_runs()
            runs[0]["examples"][0][flag] = True
            report = compare_runs(runs)
            self.assertEqual(report["summary"]["baseline_rlm"]["strict_exact_match"], 0)
            self.assertEqual(report["summary"]["baseline_rlm"]["token_f1"], 0)
            self.assertEqual(report["summary"]["baseline_rlm"]["failures"], 1)

    def test_guard_drift_rejected_and_historical_missing_disclosed(self):
        runs = matched_runs()
        self.assertTrue(compare_runs(runs)["configuration_coverage_notes"])
        for run in runs:
            run["run_config"]["consensus_guard_min_votes"] = 2
        self.assertFalse(compare_runs(runs)["configuration_coverage_notes"])
        runs[2]["run_config"]["consensus_guard_min_votes"] = 99
        with self.assertRaisesRegex(ValueError, "consensus_guard"):
            compare_runs(runs)

    def test_legacy_match_does_not_establish_strict_superiority(self):
        report = compare_runs(matched_runs())
        self.assertFalse(report["combined_higher_strict_accuracy_than_both"])
        self.assertEqual(report["summary"]["combined"]["legacy_accuracy"], 1)
        self.assertEqual(report["summary"]["combined"]["strict_exact_match"], 0)

    def test_rejects_unmatched_examples_and_settings(self):
        for change in ("example", "config"):
            runs = copy.deepcopy(matched_runs())
            if change == "example":
                runs[1]["examples"][0]["id"] = "different"
            else:
                runs[1]["run_config"]["model"] = "different"
            with self.assertRaises(ValueError):
                compare_runs(runs)

    def test_missing_delegation_is_reported(self):
        runs = matched_runs()
        runs[2]["examples"][0]["rlm_subcalls"] = 0
        report = compare_runs(runs)
        self.assertEqual(report["protocol_issues"], [
            {"condition": "combined", "id": "one", "recorded_subcalls": 0}])

    def test_alias_scoring_and_matching_are_explicit(self):
        runs = matched_runs()
        for run in runs:
            run["examples"][0]["answer_aliases"] = ["Middle Rhine Valley", "Rhine Valley"]
            run["examples"][0]["prediction"] = "Rhine Valley"
        report = compare_runs(runs)
        self.assertTrue(report["combined_matches_or_exceeds_both"])
        self.assertFalse(report["combined_higher_strict_accuracy_than_both"])
        self.assertEqual(report["summary"]["combined"]["strict_exact_match"], 1)
        runs[0]["examples"][0]["answer_aliases"] = ["Middle Rhine Valley"]
        with self.assertRaisesRegex(ValueError, "aliases"):
            compare_runs(runs)


if __name__ == "__main__":
    unittest.main()
