import copy
import os
import unittest

os.environ.setdefault("GROQ_API_KEY", "test-placeholder")

from src.multibench import digest, generate_suite, validate_splits
from src.reasoning_benchmarks import generate_reasoning_benchmarks
from experiments.run_combined import (
    ERROR_PLACEHOLDER, build_direct_long_context_prompt, build_root_prompt, build_run_output,
)


def corpus_fixture():
    """Distinct articles with intact source spans and several short paragraphs."""
    articles = []
    for index in range(40):
        paragraphs = []
        for paragraph_index in range(9):
            answer = f"Archive{index}"
            text = (f"The {answer} collection describes a regional survey in the river district. "
                    + "Researchers carefully catalogued seasonal observations and kept written records for future readers. " * 4
                    + f"The survey chapter numbered {paragraph_index} also discusses local transport.")
            paragraphs.append({"context": text, "qas": [
                {"id": f"qa-{index}-{paragraph_index}", "question": "Which collection describes a regional survey?",
                 "answers": [{"text": answer, "answer_start": text.index(answer)}]}]})
        articles.append({"title": f"Article_{index}", "paragraphs": paragraphs})
    return {"data": articles}


class MultiBenchTests(unittest.TestCase):
    def test_suite_complete_deterministic_and_manifest_matches(self):
        first = generate_suite(corpus_fixture(), {"Article_0"})
        self.assertEqual(first, generate_suite(corpus_fixture(), {"Article_0"}))
        development, evaluation, manifest = first
        self.assertEqual((len(development), len(evaluation)), (15, 30))
        expected = {"single_needle", "multi_needle", "variable_tracking", "aggregation", "real_qa"}
        self.assertEqual({row["dataset_family"] for row in evaluation}, expected)
        self.assertEqual(manifest["family_counts"], {family: {"dev": 3, "eval": 6} for family in expected})
        self.assertEqual(manifest["planned_minimum_calls_evaluation"], 330)
        self.assertNotIn("Article_0", {row.get("source_title") for row in development + evaluation})
        self.assertEqual(manifest["max_context_utf8_bytes"], max(row["context_utf8_bytes"] for row in development + evaluation))
        self.assertTrue(all(row["context_sha256"] == digest(row["context"].encode())
                            for row in development + evaluation))

    def test_independent_repeats_expand_all_evaluation_families(self):
        development, evaluation, manifest = generate_suite(corpus_fixture(), set(), repeats=2)
        self.assertEqual((len(development), len(evaluation)), (15, 60))
        self.assertEqual(len({row["id"] for row in evaluation}), 60)
        self.assertEqual(len({row["context_sha256"] for row in evaluation}), 60)
        self.assertTrue(all(counts["eval"] == 12 for counts in manifest["family_counts"].values()))

    def test_invalid_or_leaking_splits_are_rejected(self):
        splits = generate_reasoning_benchmarks()["variable_tracking"]
        for defect in ("duplicate_id", "duplicate_context", "wrong_split", "oversize",
                       "incorrect_length", "missing_gold_alias", "article_leak"):
            dev, evaluation = copy.deepcopy((splits["dev"], splits["eval"]))
            if defect == "duplicate_id":
                evaluation[0]["id"] = dev[0]["id"]
            elif defect == "duplicate_context":
                evaluation[0]["context"] = dev[0]["context"]
            elif defect == "wrong_split":
                evaluation[0]["split"] = "dev"
            elif defect == "oversize":
                evaluation[0]["context"] = "🙂" * 751
            elif defect == "incorrect_length":
                evaluation[0]["context_utf8_bytes"] += 1
            elif defect == "missing_gold_alias":
                evaluation[0]["answer_aliases"] = ["wrong"]
            else:
                dev[0]["source_title"] = evaluation[0]["source_title"] = "Leaked_article"
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                validate_splits(dev, evaluation)

    def test_empty_split_rejected(self):
        splits = generate_reasoning_benchmarks()["aggregation"]
        with self.assertRaisesRegex(ValueError, "Empty dev"):
            validate_splits([], splits["eval"])
        with self.assertRaisesRegex(ValueError, "Empty eval"):
            validate_splits(splits["dev"], [])

    def test_gold_and_oracle_metadata_never_enter_model_prompts(self):
        row = generate_reasoning_benchmarks()["variable_tracking"]["eval"][0]
        changed = copy.deepcopy(row)
        changed.update(answer="HIDDEN_REFERENCE_MARKER", answer_aliases=["HIDDEN_REFERENCE_MARKER"],
                       tracking_start="HIDDEN_METADATA_MARKER", support_statements=["HIDDEN_EVIDENCE_MARKER"])
        for builder in (build_root_prompt, build_direct_long_context_prompt):
            self.assertEqual(builder(row), builder(changed))

    def test_run_output_preserves_dimensions_item_usage_and_failure(self):
        rows = generate_reasoning_benchmarks()["variable_tracking"]["eval"][:2]
        rows[0]["context_sha256"] = digest(rows[0]["context"].encode())
        usages = [{"model_usage_summaries": {"test": {"total_calls": 2,
                   "total_input_tokens": 10, "total_output_tokens": 4}}},
                  {"model_usage_summaries": {"test": {"total_calls": 1,
                   "total_input_tokens": 8, "total_output_tokens": 1}}}]
        run = build_run_output("baseline_rlm", rows, [rows[0]["answer"], ERROR_PLACEHOLDER],
                               usages, {"max_request_token_bound": 7600},
                               [{"elapsed_seconds": 1.2, "rlm_subcalls": 1},
                                {"elapsed_seconds": 0.2, "error_type": "InputBudgetError"}])
        self.assertEqual(run["summary"]["num_examples"], 2)
        self.assertEqual(run["summary"]["failure_rate"], 0.5)
        self.assertEqual(run["summary"]["tokens"]["model_usage_summaries"]["test"]["total_calls"], 3)
        for row, result, usage in zip(rows, run["examples"], usages):
            for key in ("dataset_family", "depth_fraction", "actual_depth_fraction", "difficulty",
                        "context_words", "context_utf8_bytes", "nominal_context_words", "split", "source"):
                self.assertEqual(result[key], row[key])
            self.assertEqual(result["usage"], usage)
        self.assertTrue(run["examples"][0]["strict_correct"])
        self.assertFalse(run["examples"][1]["strict_correct"])
        self.assertTrue(run["examples"][1]["execution_failed"])


if __name__ == "__main__":
    unittest.main()
