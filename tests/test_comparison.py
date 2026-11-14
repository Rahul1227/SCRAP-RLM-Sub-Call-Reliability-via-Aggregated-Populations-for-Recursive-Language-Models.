import unittest

from experiments.compare_aggregation import compare, paired_comparison, strict_metrics


class ComparisonTests(unittest.TestCase):
    def test_verbose_or_negative_answer_is_not_exact(self):
        self.assertEqual(strict_metrics("not Middle Rhine Valley", "Middle Rhine Valley")[0], False)
        self.assertGreater(strict_metrics("Outside linebacker", "linebacker")[1], 0)
        self.assertEqual(strict_metrics("Final answer: 17%", "17%")[0], True)

    def test_paired_disagreement(self):
        report = paired_comparison([True, True, False], [False, False, True])
        self.assertEqual((report["wins"], report["losses"]), (2, 1))
        self.assertEqual(report["paired_exact_p_value_two_sided"], 1)

    def test_unanimous_discordance_detects_direction(self):
        report = paired_comparison([True] * 6, [False] * 6)
        self.assertAlmostEqual(report["paired_exact_p_value_two_sided"], 0.03125)
        self.assertEqual(report["accuracy_delta"], 1)

    def test_incomplete_traces_are_reported(self):
        report = compare({"condition": "rsa", "examples": [
            {"id": "failed", "answer": "42", "prediction": "[ERROR: no answer produced]"}]})
        self.assertEqual(report["examples_without_completed_trace"], 1)
        self.assertEqual(report["metrics"]["final"]["strict_exact_match"], 0)


if __name__ == "__main__":
    unittest.main()
