import hashlib
import re
import unittest

from src.retrieval_benchmarks import MAX_CONTEXT_BYTES, generate_retrieval_benchmarks


RECORD = re.compile(r"^Parcel (K\d{6}) has seal (V\d{6}) and a clear inspection record\.$")


class RetrievalBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.families = generate_retrieval_benchmarks()

    def test_deterministic_grid_and_independent_replicates(self):
        self.assertEqual(self.families, generate_retrieval_benchmarks())
        expanded = generate_retrieval_benchmarks(repeats=2)
        changed = generate_retrieval_benchmarks(seed=101)
        for family, splits in self.families.items():
            self.assertEqual((len(splits["dev"]), len(splits["eval"])), (3, 6))
            self.assertEqual(splits["eval"], expanded[family]["eval"][:6])
            self.assertEqual(len(expanded[family]["eval"]), 12)
            self.assertEqual(len({row["context"] for row in expanded[family]["eval"]}), 12)
            self.assertNotEqual(splits["eval"][0]["context"], changed[family]["eval"][0]["context"])
            self.assertEqual({(row["nominal_context_words"], row["depth_fraction"]) for row in splits["eval"]},
                             {(words, depth) for words in (160, 360) for depth in (0.1, 0.5, 0.9)})

    def test_gold_is_independently_recovered_from_unique_records(self):
        for family, splits in self.families.items():
            for row in splits["dev"] + splits["eval"]:
                matches = [RECORD.fullmatch(line) for line in row["context"].splitlines()]
                self.assertTrue(all(matches))
                records = [match.groups() for match in matches]
                mapping = dict(records)
                self.assertEqual(len(mapping), len(records))
                self.assertEqual(len(set(mapping.values())), len(records))
                expected = ", ".join(mapping[key] for key in row["queried_keys"])
                self.assertEqual(row["answer"], expected)
                self.assertEqual(row["answer_aliases"], [expected])
                self.assertEqual(len(row["queried_keys"]), 1 if family == "single_needle" else 3)
                for key, index, depth in zip(row["queried_keys"], row["needle_record_indices"], row["support_depth_fractions"]):
                    self.assertEqual(records[index][0], key)
                    self.assertEqual(depth, index / len(records))
                    self.assertEqual(row["context"].count(mapping[key]), 1)
                    self.assertNotIn(mapping[key], row["question"])

    def test_split_separation_and_no_gold_annotations_in_prompt(self):
        ids = []
        for splits in self.families.values():
            split_keys, split_values = {}, {}
            for split, rows in splits.items():
                split_keys[split], split_values[split] = set(), set()
                for row in rows:
                    ids.append(row["id"])
                    self.assertEqual(row["split"], split)
                    self.assertNotIn("needle", row["context"].lower())
                    self.assertNotIn("answer", row["context"].lower())
                    for line in row["context"].splitlines():
                        key, value = RECORD.fullmatch(line).groups()
                        split_keys[split].add(key)
                        split_values[split].add(value)
            self.assertFalse(split_keys["dev"] & split_keys["eval"])
            self.assertFalse(split_values["dev"] & split_values["eval"])
        self.assertEqual(len(ids), len(set(ids)))

    def test_complete_context_budget_and_measured_depth(self):
        for splits in self.families.values():
            for row in splits["dev"] + splits["eval"]:
                payload = row["context"].encode("utf-8")
                self.assertLessEqual(len(payload), MAX_CONTEXT_BYTES)
                self.assertEqual(len(payload), row["context_utf8_bytes"])
                self.assertEqual(len(row["context"].split()), row["nominal_context_words"])
                self.assertEqual(row["context_words"], row["nominal_context_words"])
                self.assertEqual(row["context_sha256"], hashlib.sha256(payload).hexdigest())
                self.assertLessEqual(abs(row["measured_depth_fraction"] - row["depth_fraction"]), 0.5 / row["record_count"])
                self.assertIn("not official", row["source_note"])

    def test_invalid_repeats_rejected(self):
        for repeats in (0, -1, 1.5, True):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                generate_retrieval_benchmarks(repeats=repeats)


if __name__ == "__main__":
    unittest.main()
