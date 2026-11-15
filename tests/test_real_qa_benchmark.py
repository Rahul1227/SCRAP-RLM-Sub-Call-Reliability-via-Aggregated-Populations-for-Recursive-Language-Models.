import copy
import hashlib
import unittest

from src.real_qa_benchmark import MAX_CONTEXT_BYTES, generate_real_qa_benchmark


def source_fixture():
    articles = []
    for index in range(20):
        paragraphs = []
        for paragraph_index in range(8):
            text = (f"Archive{index} is a carefully maintained collection in the river district. "
                    "It documents the history of regional transport and scientific observations. "
                    "Records are available to researchers studying the changing seasons and local geography. "
                    f"The chapter numbered {paragraph_index} contains maps, notes, and a detailed chronology of the area.")
            paragraphs.append({"context": text, "qas": [
                {"id": f"q{index}-{paragraph_index}", "question": "Which collection is maintained in the river district?",
                 "answers": [{"text": f"Archive{index}", "answer_start": 0}]}]})
        articles.append({"title": f"Article{index}", "paragraphs": paragraphs})
    return {"data": articles}


class RealQABenchmarkTests(unittest.TestCase):
    def test_grid_and_article_disjoint_exclusion(self):
        corpus = source_fixture()
        result = generate_real_qa_benchmark(corpus, {"Article0", "Article1"})
        self.assertEqual(result, generate_real_qa_benchmark(corpus, {"Article0", "Article1"}))
        self.assertEqual((len(result["dev"]), len(result["eval"])), (3, 6))
        all_rows = result["dev"] + result["eval"]
        titles = {row["source_title"] for row in all_rows}
        self.assertEqual(len(titles), 9)
        self.assertFalse(titles & {"Article0", "Article1"})
        self.assertEqual({(row["nominal_context_words"], row["depth_fraction"]) for row in result["eval"]},
                         {(words, depth) for words in (160, 360) for depth in (0.1, 0.5, 0.9)})
        expanded = generate_real_qa_benchmark(corpus, {"Article0", "Article1"}, repeats=2)
        self.assertEqual(expanded["eval"][:6], result["eval"])
        self.assertEqual(len({row["source_title"] for rows in expanded.values() for row in rows}), 15)

    def test_complete_source_passages_and_gold_offsets(self):
        corpus = source_fixture()
        articles = {article["title"]: article for article in corpus["data"]}
        for rows in generate_real_qa_benchmark(corpus, set()).values():
            for row in rows:
                source = articles[row["source_title"]]
                source_passages = [source["paragraphs"][index]["context"] for index in row["source_paragraph_indices"]]
                self.assertEqual(row["context"], "\n\n".join(source_passages))
                support = source["paragraphs"][row["supporting_source_paragraph_index"]]["context"]
                self.assertEqual(row["supporting_passage"], support)
                self.assertIn(support, row["context"])
                self.assertEqual(row["supporting_context_sha256"], hashlib.sha256(support.encode()).hexdigest())
                self.assertTrue(row["source_answer_annotations"])
                for answer in row["source_answer_annotations"]:
                    start, text = answer["answer_start"], answer["text"]
                    self.assertEqual(support[start:start + len(text)], text)
                self.assertEqual(set(row["answer_aliases"]), {a["text"] for a in row["source_answer_annotations"]})
                self.assertNotIn("Supporting passage", row["context"])

    def test_context_selection_independent_of_gold_labels(self):
        original = source_fixture()
        changed = copy.deepcopy(original)
        for article in changed["data"]:
            for paragraph in article["paragraphs"]:
                text = paragraph["context"]
                paragraph["qas"][0]["answers"] = [{"text": "river district", "answer_start": text.index("river district")}]
        before = generate_real_qa_benchmark(original, set())
        after = generate_real_qa_benchmark(changed, set())
        for split in ("dev", "eval"):
            self.assertEqual([row["context"] for row in before[split]], [row["context"] for row in after[split]])
            self.assertNotEqual([row["answer"] for row in before[split]], [row["answer"] for row in after[split]])

    def test_budget_and_measured_depth(self):
        for rows in generate_real_qa_benchmark(source_fixture(), set()).values():
            for row in rows:
                context = row["context"]
                self.assertEqual(row["context_utf8_bytes"], len(context.encode()))
                self.assertLessEqual(row["context_utf8_bytes"], MAX_CONTEXT_BYTES)
                self.assertEqual(row["context_words"], len(context.split()))
                before = context[:context.index(row["supporting_passage"]) ]
                self.assertEqual(row["measured_depth_fraction"], len(before.split()) / len(context.split()))
                self.assertLess(abs(row["context_words"] - row["nominal_context_words"]), 60)

    def test_invalid_annotations_skipped_and_insufficient_sources_rejected(self):
        corpus = source_fixture()
        for article in corpus["data"]:
            article["paragraphs"][0]["qas"][0]["answers"][0]["answer_start"] = 3
        result = generate_real_qa_benchmark(corpus, set())
        self.assertTrue(all(row["supporting_source_paragraph_index"] == 1 for rows in result.values() for row in rows))
        with self.assertRaisesRegex(ValueError, "distinct unused"):
            generate_real_qa_benchmark({"data": corpus["data"][:3]}, set())
        with self.assertRaisesRegex(ValueError, "positive integer"):
            generate_real_qa_benchmark(corpus, set(), repeats=0)


if __name__ == "__main__":
    unittest.main()
