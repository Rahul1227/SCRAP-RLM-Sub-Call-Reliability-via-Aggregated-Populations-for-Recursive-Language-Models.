import copy
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("GROQ_API_KEY", "test-placeholder")

from src.challenge_benchmark import (
    FAMILIES, MAX_CONTEXT_BYTES, SEED, audit_saved_suite, generate_item, generate_suite,
    solve_item, solve_source, validate_suite,
)
from src.task_scoring import score_task
from src.nim_client import request_token_upper_bound
from src.prompts import build_aggregation_prompt
from experiments.run_combined import (
    add_rlm_to_path, build_direct_long_context_prompt, build_root_prompt,
    verification_system_prompt,
)


class ChallengeBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev, cls.evaluation, cls.manifest = generate_suite()

    def test_deterministic_complete_disjoint_suite(self):
        self.assertEqual((self.dev, self.evaluation, self.manifest), generate_suite())
        self.assertEqual((len(self.dev), len(self.evaluation)), (10, 30))
        self.assertEqual(Counter(row["dataset_family"] for row in self.evaluation), {family: 6 for family in FAMILIES})
        self.assertEqual(Counter(row["dataset_family"] for row in self.dev), {family: 2 for family in FAMILIES})
        self.assertEqual(len({row["id"] for row in self.dev + self.evaluation}), 40)
        self.assertEqual(len({row["context_sha256"] for row in self.dev + self.evaluation}), 40)
        for split, rows, prefix in (("dev", self.dev, "D"), ("eval", self.evaluation, "E")):
            for row in rows:
                self.assertEqual(row["split"], split)
                namespaces = re.findall(r"\b([DE])-(?:TU|MH|CA|SP|OC)[0-9]{2}-", row["context"])
                self.assertEqual(set(namespaces), {prefix})
        self.assertNotEqual(self.dev[0]["generation_seed"], self.evaluation[0]["generation_seed"])
        self.assertNotEqual(generate_suite(SEED + 1)[1], self.evaluation)

    def test_lengths_hashes_and_distributed_evidence(self):
        for row in self.dev + self.evaluation:
            with self.subTest(item=row["id"]):
                self.assertEqual(row["context_words"], len(row["context"].split()))
                self.assertEqual(row["context_utf8_bytes"], len(row["context"].encode("utf-8")))
                self.assertLessEqual(row["context_utf8_bytes"], MAX_CONTEXT_BYTES)
                self.assertTrue(450 <= row["context_words"] <= 650)
                self.assertEqual(row["context_sha256"], hashlib.sha256(row["context"].encode()).hexdigest())
                self.assertGreaterEqual(len(row["support_statements"]), 3)
                self.assertGreater(max(row["support_depth_fractions"]) - min(row["support_depth_fractions"]), 0.3)
                blocks = row["context"].split("\n\n")
                self.assertEqual([blocks[i] for i in row["support_record_indices"]], row["support_statements"])
                self.assertIsNone(row["depth_fraction"])

    def test_all_oracles_have_valid_typed_gold(self):
        for row in self.dev + self.evaluation:
            with self.subTest(item=row["id"]):
                self.assertEqual(row["answer"], solve_item(row))
                self.assertTrue(score_task(row["answer"], row["answer_aliases"], row["answer_type"])["strict_correct"])
                if row["answer_type"] == "ordered_identifiers":
                    self.assertEqual(len(row["answer"].split(",")), 3)
                if row["answer_type"] == "identifier":
                    self.assertRegex(row["answer"], r"-[A-HJ-NP-Z2-9]{8}$")

    def test_source_only_audit_recovers_every_reference_without_metadata(self):
        for row in self.dev + self.evaluation:
            with self.subTest(item=row["id"]):
                self.assertEqual(solve_source(row["context"], row["question"], row["dataset_family"]), row["answer"])
                # Record order cannot silently become part of any stated rule.
                reversed_context = "\n\n".join(reversed(row["context"].split("\n\n")))
                self.assertEqual(solve_source(reversed_context, row["question"], row["dataset_family"]), row["answer"])

    def test_source_audit_rejects_changed_facts_even_with_refreshed_metadata(self):
        for family in FAMILIES:
            dev, evaluation = copy.deepcopy((self.dev, self.evaluation))
            row = next(item for item in dev if item["dataset_family"] == family)
            if family == "conditional_aggregation":
                # All eligible shipments have at least three units; removing
                # every unit changes the source answer, independently of gold.
                replacements = {f"units {record['units']}.": "units 0." for record in row["oracle"]["records"]}
            else:
                answer = row["answer"].split(", ")[0]
                replacements = {answer: "SOURCE-CONTRADICTION"}
            for old, new in replacements.items():
                row["context"] = row["context"].replace(old, new)
                row["support_statements"] = [text.replace(old, new) for text in row["support_statements"]]
            row["context_words"] = len(row["context"].split())
            row["context_utf8_bytes"] = len(row["context"].encode("utf-8"))
            row["context_sha256"] = hashlib.sha256(row["context"].encode("utf-8")).hexdigest()
            # The previous validator checked these structured facts against
            # themselves and accepted this contradictory visible source.
            self.assertEqual(solve_item(row), row["answer"])
            with self.subTest(family=family), self.assertRaisesRegex(ValueError, "Visible source/reference mismatch"):
                validate_suite(dev, evaluation)

    def test_source_audit_rejects_malformed_rules_questions_and_ambiguous_links(self):
        row = generate_item("multi_hop", "dev", 0)
        context, question, family = row["context"], row["question"], row["dataset_family"]
        first_link = next(block for block in context.split("\n\n") if block.startswith("Dispatch "))
        conflicting_link = first_link.replace("uses route ", "uses route CONTRADICTORY-")
        cases = (
            (context.replace("Record order does not change an assignment.", "Record order changes an assignment."), question),
            (context, question.replace("all four", "only three")),
            (context + "\n\n" + conflicting_link, question),
            (context + "\n\n" + first_link, question),
            (context.replace(first_link, first_link.replace("uses route", "may use route")), question),
        )
        for index, (bad_context, bad_question) in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ValueError):
                solve_source(bad_context, bad_question, family)

    def test_source_dates_and_latest_ties_are_validated(self):
        row = generate_item("temporal_updates", "dev", 0)
        with self.assertRaises(ValueError):
            solve_source(row["context"], row["question"].replace(row["oracle"]["cutoff"], "2026-06-99"), row["dataset_family"])
        row = generate_item("source_precedence", "dev", 0)
        oracle = row["oracle"]
        winner = max((record for record in oracle["documents"] if record["kind"] == "correction" and record["signed"]
                      and record["site"] == oracle["site"] and record["register"] == oracle["register"]), key=lambda record: record["sequence"])
        paragraph = next(block for block in row["context"].split("\n\n") if winner["permit"] in block)
        contradiction = paragraph.replace(winner["permit"], "OTHER-PERMIT")
        with self.assertRaisesRegex(ValueError, "unresolved tie"):
            solve_source(row["context"] + "\n\n" + contradiction, row["question"], row["dataset_family"])

    def test_validation_rejects_alias_expansion_answer_type_and_support_drift(self):
        for defect in ("aliases", "answer_type", "indices", "depths", "partial_support"):
            dev, evaluation = copy.deepcopy((self.dev, self.evaluation))
            row = dev[0]
            if defect == "aliases":
                row["answer_aliases"].append("ALSO-COUNT-AS-CORRECT")
            elif defect == "answer_type":
                row["answer_type"] = "qa"
            elif defect == "indices":
                row["support_record_indices"][0] = -1
            elif defect == "depths":
                row["support_depth_fractions"][0] += 0.1
            else:
                row["support_statements"][0] = row["support_statements"][0][:20]
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                validate_suite(dev, evaluation)

    def test_no_record_index_encodes_the_winning_value(self):
        temporal_winners, precedence_winners, ordered_winners = set(), set(), set()
        count_values = set()
        for row in self.dev + self.evaluation:
            data = row["oracle"]
            if row["dataset_family"] == "temporal_updates":
                temporal_winners.add(next(i for i, item in enumerate(data["updates"]) if item["permit"] == row["answer"]))
            elif row["dataset_family"] == "source_precedence":
                precedence_winners.add(next(i for i, item in enumerate(data["documents"]) if item["permit"] == row["answer"]))
            elif row["dataset_family"] == "ordered_constraints":
                for answer in row["answer"].split(", "):
                    ordered_winners.add(next(i % 3 for i, item in enumerate(data["records"]) if item["certificate"] == answer))
            elif row["dataset_family"] == "conditional_aggregation" and data["operation"] == "count":
                count_values.add(row["answer"])
        self.assertGreater(len(temporal_winners), 1)
        self.assertGreater(len(precedence_winners), 1)
        self.assertGreater(len(ordered_winners), 1)
        self.assertGreater(len(count_values), 1)

    def test_temporal_rule_uses_effective_dates_and_filing_cutoff(self):
        row = generate_item("temporal_updates", "dev", 0)
        data = row["oracle"]
        eligible = [item for item in data["updates"] if item["station"] == data["station"] and item["effective"] <= data["cutoff"]]
        cancelled_id = next(item["record"] for item in data["revocations"] if item["filed"] <= data["cutoff"])
        self.assertNotEqual(next(item["permit"] for item in data["updates"] if item["record"] == cancelled_id), row["answer"])
        self.assertEqual(max((item for item in eligible if item["record"] != cancelled_id), key=lambda x: x["effective"])["permit"], row["answer"])
        # A later cancellation of the winner must not affect the earlier lookup.
        self.assertTrue(any(item["filed"] > data["cutoff"] for item in data["revocations"]))
        changed = copy.deepcopy(row)
        changed["oracle"]["cutoff"] = "2026-06-28"
        future = next(item for item in data["updates"] if item["station"] == data["station"] and item["effective"] == "2026-06-26")
        self.assertEqual(solve_item(changed), future["permit"])
        for item in data["updates"]:
            self.assertIn(f"Update {item['record']}: station {item['station']}; effective {item['effective']}; permit {item['permit']}.", row["context"])

    def test_multi_hop_needs_four_link_types(self):
        row = generate_item("multi_hop", "dev", 0)
        current = row["oracle"]["start"]
        for kind in ("dispatch_route", "route_team", "team_cabinet", "cabinet_seal"):
            mapping = row["oracle"]["links"][kind]
            self.assertEqual(len(mapping), 4)
            next_value = mapping[current]
            self.assertIn(current, row["context"])
            self.assertIn(next_value, row["context"])
            current = next_value
        self.assertEqual(row["answer"], current)
        changed = copy.deepcopy(row)
        route = changed["oracle"]["links"]["dispatch_route"][changed["oracle"]["start"]]
        existing = changed["oracle"]["links"]["route_team"][route]
        changed["oracle"]["links"]["route_team"][route] = next(value for value in changed["oracle"]["links"]["route_team"].values() if value != existing)
        self.assertNotEqual(solve_item(changed), row["answer"])

    def test_aggregation_signed_latest_override_and_filters(self):
        for index in (0, 1):
            row = generate_item("conditional_aggregation", "dev", index)
            data = row["oracle"]
            eligible = []
            for item in data["records"]:
                status = item["status"]
                if item == data["records"][0]:
                    status = "held"
                elif item == data["records"][1]:
                    status = "released"
                if item["zone"] == "west" and item["category"] == "medical" and status == "released":
                    eligible.append(item)
            expected = sum(item["units"] for item in eligible) if index == 0 else len(eligible)
            self.assertEqual(row["answer"], str(expected))
            self.assertNotIn(data["records"][0], eligible)
            self.assertIn(data["records"][1], eligible)
            self.assertIn(data["records"][2], eligible)
            changed = copy.deepcopy(row)
            changed["oracle"]["notices"] = [item for item in changed["oracle"]["notices"] if item["signed"]]
            self.assertEqual(solve_item(changed), row["answer"])

    def test_precedence_ignores_unsigned_other_site_and_other_register(self):
        row = generate_item("source_precedence", "dev", 0)
        data = row["oracle"]
        expected = max((item for item in data["documents"] if item["kind"] == "correction" and item["signed"]
                        and item["site"] == data["site"] and item["register"] == data["register"]), key=lambda x: x["sequence"])
        self.assertEqual(row["answer"], expected["permit"])
        self.assertNotEqual(row["answer"], max(data["documents"], key=lambda x: x["sequence"])["permit"])
        changed = copy.deepcopy(row)
        changed["oracle"]["documents"] = [item for item in data["documents"] if item["kind"] != "correction"]
        self.assertEqual(solve_item(changed), next(item["permit"] for item in data["documents"] if item["kind"] == "register"))
        for item in data["documents"]:
            self.assertIn(f"sequence {item['sequence']}; {'signed' if item['signed'] else 'unsigned'}; permit {item['permit']}", row["context"])

    def test_ordered_constraints_apply_eligibility_then_issue_date_then_query_order(self):
        row = generate_item("ordered_constraints", "dev", 0)
        data = row["oracle"]
        answers = row["answer"].split(", ")
        for asset, answer in zip(data["assets"], answers):
            matching = [item for item in data["records"] if item["asset"] == asset]
            self.assertEqual(len(matching), 3)
            active = [item for item in matching if item["status"] == "active" and item["valid_from"] <= "2026-07-15" <= item["valid_until"]]
            self.assertEqual(len(active), 2)
            self.assertEqual(answer, max(active, key=lambda x: x["issued"])["certificate"])
        changed = copy.deepcopy(row)
        changed["oracle"]["assets"].reverse()
        self.assertEqual(solve_item(changed), ", ".join(reversed(answers)))
        self.assertFalse(score_task(", ".join(reversed(answers)), [row["answer"]], "ordered_identifiers")["strict_correct"])

    def test_gold_and_support_metadata_do_not_enter_prompts(self):
        for row in self.dev + self.evaluation:
            changed = copy.deepcopy(row)
            changed.update(answer="HIDDEN_GOLD_SENTINEL", answer_aliases=["HIDDEN_GOLD_SENTINEL"],
                           oracle={"secret": "HIDDEN_ORACLE_SENTINEL"}, support_statements=["HIDDEN_SUPPORT_SENTINEL"])
            for builder in (build_root_prompt, build_direct_long_context_prompt):
                self.assertEqual(builder(row), builder(changed))
                self.assertNotIn("SENTINEL", builder(changed))
            self.assertNotRegex(row["context"], r"(?i)\b(gold|oracle|supporting evidence|correct answer)\b")

    def test_actual_verifier_and_synthesis_short_answer_requests_fit_budget(self):
        add_rlm_to_path()
        from src.verification_protocol import VerificationProtocol, VerifiedLocalREPL
        response = SimpleNamespace(success=True, chat_completion=SimpleNamespace(response="EXAMPLE"))
        for row in self.dev + self.evaluation:
            protocol = VerificationProtocol(row["question"], row["context"])
            environment = VerifiedLocalREPL(protocol=protocol, context_payload=protocol.context)
            try:
                with patch("src.verification_protocol.send_lm_request", return_value=response) as sender:
                    environment.verify(row["context"])
                    verifier_text = sender.call_args.args[1].prompt
            finally:
                environment.cleanup()
            flat = [{"role": "user", "content": build_direct_long_context_prompt(row)}]
            verifier = [{"role": "user", "content": verifier_text}]
            root = [{"role": "system", "content": verification_system_prompt()},
                    {"role": "user", "content": build_root_prompt(row)}]
            candidates = [row["answer"] + " " * 128 for _ in range(3)]
            for messages in (flat, verifier, root):
                self.assertLessEqual(request_token_upper_bound(messages, 1000), 7600)
            for messages in (flat, verifier):
                synthesis = messages + [{"role": "user", "content": build_aggregation_prompt(
                    "Use the original request and evidence in the preceding conversation.", candidates)}]
                self.assertLessEqual(request_token_upper_bound(synthesis, 1000), 7600)

    def test_saved_files_and_smoke_hashes_match_construction(self):
        directory = Path(__file__).resolve().parents[1] / "data"
        manifest = json.loads((directory / "challenge_qa_manifest.json").read_text(encoding="utf-8"))
        for split, expected in (("dev", self.dev), ("eval", self.evaluation)):
            payload = (directory / f"challenge_qa_{split}.json").read_bytes()
            self.assertEqual(hashlib.sha256(payload).hexdigest(), manifest[f"{split}_sha256"])
            self.assertEqual(json.loads(payload), expected)
        smoke_payload = (directory / "challenge_qa_smoke.json").read_bytes()
        self.assertEqual(hashlib.sha256(smoke_payload).hexdigest(), manifest["smoke_sha256"])
        smoke = json.loads(smoke_payload)
        self.assertEqual(smoke, [next(row for row in self.dev if row["dataset_family"] == family) for family in FAMILIES])
        self.assertEqual(manifest["primary_scoring"], "task_specific_exact")
        self.assertEqual(manifest["scoring_version"], "task-specific-exact-v1")

    def test_saved_suite_audit_is_read_only_and_checks_subset_identity(self):
        directory = Path(__file__).resolve().parents[1] / "data"
        paths = [directory / f"challenge_qa_{suffix}.json" for suffix in ("dev", "eval", "smoke", "manifest")]
        before = {path.name: path.read_bytes() for path in paths}
        result = audit_saved_suite(directory)
        self.assertEqual(result["status"], "passed")
        self.assertEqual((result["dev_items"], result["eval_items"], result["smoke_items"]), (10, 30, 5))
        self.assertEqual(result["source_only_references_checked"], 40)
        self.assertEqual(before, {path.name: path.read_bytes() for path in paths})
        with tempfile.TemporaryDirectory() as temporary:
            copied = Path(temporary)
            for path in paths:
                shutil.copy2(path, copied / path.name)
            smoke_path = copied / "challenge_qa_smoke.json"
            smoke = json.loads(smoke_path.read_bytes())
            smoke.reverse()
            payload = json.dumps(smoke).encode("utf-8")
            smoke_path.write_bytes(payload)
            manifest_path = copied / "challenge_qa_manifest.json"
            manifest = json.loads(manifest_path.read_bytes())
            manifest["smoke_sha256"] = hashlib.sha256(payload).hexdigest()
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "declared development subset"):
                audit_saved_suite(copied)
            smoke_path.write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError, "dataset hash mismatch"):
                audit_saved_suite(copied)

    def test_validation_rejects_missing_evidence_wrong_gold_and_duplicates(self):
        for defect in ("reference", "evidence", "duplicate", "budget"):
            dev, evaluation = copy.deepcopy((self.dev, self.evaluation))
            if defect == "reference":
                evaluation[0]["answer"] = "WRONG"
            elif defect == "evidence":
                evaluation[0]["support_statements"][0] = "Not in source"
            elif defect == "duplicate":
                evaluation[0]["id"] = dev[0]["id"]
            else:
                evaluation[0]["context"] += " extra" * 1000
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                validate_suite(dev, evaluation)


if __name__ == "__main__":
    unittest.main()
