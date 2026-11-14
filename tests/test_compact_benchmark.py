import copy
import unittest

from src.compact_benchmark import (
    MAX_CONTEXT_BYTES, MAX_CONTEXT_WORDS, generate_benchmark, previous_titles,
)


def corpus_fixture():
    articles = []
    for article_index in range(18):
        paragraphs = []
        for paragraph_index in range(7):
            answer = f"Archive{article_index}"
            text = (f"The {answer} collection describes a regional survey in the river district. "
                    + "Researchers carefully catalogued seasonal observations and kept written records for future readers. " * 5
                    + f"The survey chapter numbered {paragraph_index} also discusses local transport.")
            paragraphs.append({"context": text, "qas": [
                {"id": f"qa-{article_index}-{paragraph_index}",
                 "question": "Which collection describes a regional survey?",
                 "answers": [{"text": answer, "answer_start": text.index(answer)}]}]})
        articles.append({"title": f"Article_{article_index}", "paragraphs": paragraphs})
    return {"data": articles}


class CompactBenchmarkTests(unittest.TestCase):
    def test_split_is_deterministic_complete_and_article_disjoint(self):
        first = generate_benchmark(corpus_fixture(), {"Article_0"})
        self.assertEqual(first, generate_benchmark(corpus_fixture(), {"Article_0"}))
        dev, evaluation, manifest = first
        self.assertEqual((len(dev), len(evaluation)), (3, 12))
        dev_titles = {row["source_title"] for row in dev}
        eval_titles = {row["source_title"] for row in evaluation}
        self.assertFalse(dev_titles & eval_titles)
        self.assertNotIn("Article_0", dev_titles | eval_titles)
        self.assertEqual(len(manifest["evaluation"]), 12)

    def test_budget_preserves_complete_support_and_aliases(self):
        dev, evaluation, _ = generate_benchmark(corpus_fixture(), set())
        for row in dev + evaluation:
            self.assertLessEqual(row["context_words"], MAX_CONTEXT_WORDS)
            self.assertLessEqual(row["context_utf8_bytes"], MAX_CONTEXT_BYTES)
            self.assertIn(row["answer"], row["context"])
            self.assertEqual(row["answer_aliases"], [row["answer"]])
            self.assertGreater(len(row["source_paragraph_indices"]), 1)
            self.assertNotIn("Supporting passage", row["context"])

    def test_insufficient_distinct_sources_rejected(self):
        corpus = corpus_fixture()
        corpus["data"] = corpus["data"][:4]
        with self.assertRaisesRegex(ValueError, "distinct unused articles"):
            generate_benchmark(corpus, set())

    def test_bad_annotation_not_selected(self):
        corpus = copy.deepcopy(corpus_fixture())
        for article in corpus["data"]:
            article["paragraphs"][0]["qas"][0]["answers"][0]["answer_start"] = 0
        dev, evaluation, _ = generate_benchmark(corpus, set())
        self.assertTrue(all(row["supporting_source_paragraph_index"] == 1 for row in dev + evaluation))

    def test_context_construction_does_not_depend_on_answer_label(self):
        corpus = corpus_fixture()
        original = generate_benchmark(corpus, set())
        for article in corpus["data"]:
            for paragraph in article["paragraphs"]:
                paragraph["qas"][0]["answers"] = [
                    {"text": "Researchers", "answer_start": paragraph["context"].index("Researchers")},
                    {"text": "Researchers carefully", "answer_start": paragraph["context"].index("Researchers")},
                ]
        changed = generate_benchmark(corpus, set())
        for original_split, changed_split in zip(original[:2], changed[:2]):
            self.assertEqual([row["context"] for row in original_split], [row["context"] for row in changed_split])
            self.assertTrue(all(len(row["answer_aliases"]) == 2 for row in changed_split))

    def test_historical_titles_are_read_without_importing_config(self):
        titles = previous_titles()
        self.assertEqual(len(titles), 11)
        self.assertIn("Warsaw", titles)


if __name__ == "__main__":
    unittest.main()
