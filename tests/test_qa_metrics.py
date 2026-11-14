import unittest

from src.qa_metrics import score_strict_qa


class QAMetricsTests(unittest.TestCase):
    def test_official_aliases_are_symmetric(self):
        score = score_strict_qa("The Denver Broncos.", ["Denver", "Denver Broncos"])
        self.assertTrue(score["strict_correct"])
        self.assertEqual(score["token_f1"], 1)

    def test_wrong_negation_does_not_get_exact_credit(self):
        score = score_strict_qa("not Middle Rhine Valley", ["Middle Rhine Valley"])
        self.assertFalse(score["strict_correct"])
        self.assertLess(score["token_f1"], 1)

    def test_does_not_extract_an_incidental_number(self):
        self.assertFalse(score_strict_qa("The context contains 1972 characters", ["1972"])["strict_correct"])

    def test_invalid_or_unexecuted_output_is_a_failure(self):
        for prediction in ("", "Error: Internal Server Error", "```repl\nanswer=1972\n```"):
            self.assertEqual(score_strict_qa(prediction, ["1972"])["token_f1"], 0)


if __name__ == "__main__":
    unittest.main()
