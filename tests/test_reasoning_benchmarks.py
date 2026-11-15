import re
import unittest

from src.reasoning_benchmarks import MAX_CONTEXT_BYTES, generate_reasoning_benchmarks


def tracking_oracle(row):
    """Read the model-visible text only, without generator evidence metadata."""
    definitions = re.findall(r"\b(V\w+) equals (\w+)\.", row["context"])
    graph = dict(definitions)
    if len(graph) != len(definitions):
        raise AssertionError("A variable was defined twice")
    start = re.search(r"tag does (V\w+) equal", row["question"]).group(1)
    visited = set()
    while start in graph:
        if start in visited:
            raise AssertionError("Assignment cycle")
        visited.add(start)
        start = graph[start]
    return start, len(visited) - 1


def aggregation_oracle(row):
    """Parse the rendered table and filters rather than reuse generated records."""
    records = re.findall(r"^(R\w+) (north|south|east|west) (open|closed) (\d+)$",
                         row["context"], flags=re.M)
    zone = re.search(r"zone (north|south|east|west)", row["question"]).group(1)
    state = re.search(r"state (open|closed)", row["question"]).group(1)
    matches = [record for record in records if record[1:3] == (zone, state)]
    answer = len(matches) if "How many" in row["question"] else sum(int(record[3]) for record in matches)
    return str(answer), records, matches


class ReasoningBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.datasets = generate_reasoning_benchmarks()

    def test_determinism_seed_sensitivity_and_matrix(self):
        self.assertEqual(self.datasets, generate_reasoning_benchmarks())
        changed = generate_reasoning_benchmarks(seed=8)
        for family, splits in self.datasets.items():
            self.assertEqual((len(splits["dev"]), len(splits["eval"])), (3, 6))
            self.assertNotEqual(splits["eval"][0]["context"], changed[family]["eval"][0]["context"])
            self.assertEqual({(row["nominal_context_words"], row["depth_fraction"])
                              for row in splits["eval"]},
                             {(words, depth) for words in (160, 360) for depth in (0.1, 0.5, 0.9)})

    def test_independent_oracles_match_every_gold(self):
        data = generate_reasoning_benchmarks(repeats=4)
        for family, splits in data.items():
            for row in splits["dev"] + splits["eval"]:
                if family == "variable_tracking":
                    answer, hops = tracking_oracle(row)
                    self.assertEqual(answer, row["answer"])
                    self.assertEqual(hops, row["tracking_hops"])
                    self.assertEqual(row["context"].count(row["answer"]), 1)
                    self.assertNotIn(row["answer"], row["question"])
                else:
                    answer, records, matches = aggregation_oracle(row)
                    self.assertEqual(answer, row["answer"])
                    self.assertEqual(len(records), len(row["records"]))
                    self.assertEqual({match[0] for match in matches}, set(row["matching_record_ids"]))
                    self.assertTrue(matches)
                    self.assertLess(len(matches), len(records))
                    # Both filters exclude at least one near-match record.
                    self.assertTrue(any(record[1] == row["query_zone"] and record[2] != row["query_state"]
                                        for record in records))
                    self.assertTrue(any(record[1] != row["query_zone"] and record[2] == row["query_state"]
                                        for record in records))

    def test_split_entities_and_replicas_are_disjoint(self):
        for family, splits in generate_reasoning_benchmarks(repeats=3).items():
            all_rows = splits["dev"] + splits["eval"]
            self.assertEqual(len({row["id"] for row in all_rows}), len(all_rows))
            self.assertEqual(len({row["context"] for row in all_rows}), len(all_rows))
            entity_pattern = r"\bV[DE]\d{3}[a-z]\b" if family == "variable_tracking" else r"\bR[DE]\d{5}\b"
            dev_entities = set().union(*(set(re.findall(entity_pattern, row["context"])) for row in splits["dev"]))
            eval_entities = set().union(*(set(re.findall(entity_pattern, row["context"])) for row in splits["eval"]))
            self.assertTrue(dev_entities)
            self.assertTrue(eval_entities)
            self.assertFalse(dev_entities & eval_entities)

    def test_budget_metadata_and_placement_are_exact(self):
        required = {"id", "context", "question", "answer", "answer_aliases", "dataset_family",
                    "split", "context_words", "context_utf8_bytes", "depth_fraction",
                    "nominal_context_words", "difficulty", "source", "generation_seed"}
        for splits in self.datasets.values():
            for row in splits["dev"] + splits["eval"]:
                self.assertTrue(required <= row.keys())
                self.assertEqual(row["context_words"], len(row["context"].split()))
                self.assertEqual(row["context_words"], row["nominal_context_words"])
                self.assertEqual(row["context_utf8_bytes"], len(row["context"].encode()))
                self.assertLessEqual(row["context_utf8_bytes"], MAX_CONTEXT_BYTES)
                self.assertEqual(row["answer_aliases"], [row["answer"]])
                first_block_line = ("Each equality" if row["dataset_family"] == "variable_tracking"
                                    else "The table columns")
                prefix = row["context"].split(first_block_line)[0]
                self.assertAlmostEqual(row["actual_depth_fraction"], len(prefix.split()) / row["context_words"])
                self.assertNotIn("answer:", row["context"].casefold())
                self.assertNotIn("gold", row["context"].casefold())

    def test_repeats_invalid_arguments(self):
        for repeats in (0, -1, 0.5, True):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                generate_reasoning_benchmarks(repeats=repeats)

    def test_structural_difficulty_is_matched_across_lengths(self):
        for family, splits in self.datasets.items():
            for depth in (0.1, 0.5, 0.9):
                matching = [row for row in splits["eval"] if row["depth_fraction"] == depth]
                self.assertEqual(len(matching), 2)
                self.assertEqual(matching[0]["difficulty"], matching[1]["difficulty"])
                if family == "aggregation":
                    self.assertEqual(len(matching[0]["records"]), len(matching[1]["records"]))


if __name__ == "__main__":
    unittest.main()
