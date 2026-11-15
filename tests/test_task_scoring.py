import json
import unittest

from src.qa_metrics import score_strict_qa
from src.task_scoring import SCORING_VERSION, score_task


class TaskScoringTests(unittest.TestCase):
    def test_numeric_signs_decimals_and_units_are_semantic(self):
        for answer_type, prediction, gold, correct in (
            ("integer", "-5", "5", False),
            ("integer", "+005", "5", True),
            ("integer", "5.0", "5", False),
            ("integer", "5 kg", "5", False),
            ("integer", "5%", "5", False),
            ("integer", "5.", "5", False),
            ("decimal", "1.5", "15", False),
            ("decimal", "-1.50", "1.5", False),
            ("decimal", "1.50", "1.5", True),
            ("decimal", ".5", "0.50", True),
            ("decimal", "1e3", "1000", False),
            ("decimal", "1,000", "1000", False),
            ("decimal", "NaN", "5", False),
            ("decimal", "Infinity", "5", False),
            ("decimal", "1.5 meters", "1.5", False),
            ("decimal", "unknown", "1.5", False),
        ):
            with self.subTest(answer_type=answer_type, prediction=prediction, gold=gold):
                self.assertEqual(score_task(prediction, [gold], answer_type)["strict_correct"], correct)

    def test_decimal_comparison_does_not_round_through_binary_float(self):
        self.assertFalse(score_task("9007199254740993", ["9007199254740992"], "decimal")["strict_correct"])
        self.assertFalse(score_task("0.10000000000000001", ["0.1"], "decimal")["strict_correct"])

    def test_identifiers_preserve_case_punctuation_and_exact_token(self):
        for prediction, correct in ((" Tag_a-1 ", True), ("tag_a-1", False),
                                    ("Tag_a1", False), ("Tag_a-1.", False),
                                    ("not Tag_a-1", False), ("unknown", False)):
            with self.subTest(prediction=prediction):
                self.assertEqual(score_task(prediction, ["Tag_a-1"], "identifier")["strict_correct"], correct)

    def test_ordered_list_whitespace_is_ignored_but_order_cardinality_are_required(self):
        gold = ["V1, V2, V3"]
        for prediction, correct in (("V1,V2,V3", True), (" V1,\n V2 , V3 ", True),
                                    ("V2,V1,V3", False), ("V1,V2", False),
                                    ("V1,V2,V3,V4", False), ("V1,V2,V3,", False),
                                    ("V1,V2,V2", False), ("v1,V2,V3", False),
                                    ("The list is V1,V2,V3", False), ("V1 V2 V3", False)):
            with self.subTest(prediction=prediction):
                self.assertEqual(score_task(prediction, gold, "ordered_identifiers")["strict_correct"], correct)

    def test_only_entire_wrappers_are_accepted_for_typed_answers(self):
        for prediction in ("Answer: -5", "FINAL ANSWER:\n-5", r"\boxed{-5}", r"$\boxed{-5}$"):
            self.assertTrue(score_task(prediction, ["-5"], "integer")["strict_correct"])
        for prediction in ("not Answer: -5", "Answer: -5 is wrong", r"not \boxed{-5}",
                           r"\boxed{-5} or 5", r"$\boxed{-5}", r"\boxed{-5}$",
                           "```\n-5\n```", "Error: -5", "", "Answer: unknown"):
            with self.subTest(prediction=prediction):
                self.assertFalse(score_task(prediction, ["-5"], "integer")["strict_correct"])

    def test_aliases_are_supported_without_partial_matches(self):
        self.assertTrue(score_task("ABC", ["ABC", "DEF"], "identifier")["strict_correct"])
        self.assertFalse(score_task("AB", ["ABC", "DEF"], "identifier")["strict_correct"])

    def test_qa_delegates_existing_score_and_exposes_both_versions(self):
        expected = score_strict_qa("The Denver Broncos.", ["Denver Broncos"])
        actual = score_task("The Denver Broncos.", ["Denver Broncos"], "qa")
        for key in ("strict_correct", "token_f1", "strict_extracted_answer"):
            self.assertEqual(actual[key], expected[key])
        self.assertEqual(actual["qa_scoring_version"], expected["scoring_version"])
        self.assertEqual(actual["scoring_version"], SCORING_VERSION)

    def test_invalid_reference_schemas_fail_instead_of_inflating_success(self):
        for references, answer_type in (([], "qa"), ([""], "qa"), ("5", "integer"),
                                        (["NaN"], "decimal"), (["5 kg"], "integer"),
                                        (["one word"], "identifier"), (["V1,,V2"], "ordered_identifiers"),
                                        (["V1,V2", "V1"], "ordered_identifiers")):
            with self.subTest(references=references, answer_type=answer_type), self.assertRaises(ValueError):
                score_task("5", references, answer_type)
        with self.assertRaises(ValueError):
            score_task("5", ["5"], "unsupported")
        with self.assertRaises(ValueError):
            score_task(None, ["5"], "integer")

    def test_results_are_json_serializable_and_invalid_values_remain_null(self):
        self.assertIn('"parsed_answer": "1.50"', json.dumps(score_task("1.50", ["1.5"], "decimal")))
        self.assertIsNone(score_task("unknown", ["1.5"], "decimal")["parsed_answer"])


if __name__ == "__main__":
    unittest.main()
