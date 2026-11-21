import json
import os
from pathlib import Path
import unittest

os.environ.setdefault("GROQ_API_KEY", "offline-test-key")

from src.aggregator import RSAAggregator
from src.nim_client import request_token_upper_bound
from src.prompts import build_aggregation_prompt, build_candidate_messages


class ScriptedClient:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.calls = []

    def chat_completion(self, messages, temperature=None):
        self.calls.append([dict(message) for message in messages])
        return next(self.answers)


def make_aggregator(answers, population_size=3, **kwargs):
    client = ScriptedClient(answers)
    return RSAAggregator(
        client=client, population_size=population_size, aggregation_k=2,
        num_rounds=1, outputs_per_round=1, max_workers=1, **kwargs
    ), client


class AggregationTests(unittest.TestCase):
    def test_final_synthesis_sees_every_candidate_without_extra_calls(self):
        aggregator, client = make_aggregator(["North", "South", "East", "East"])
        completed = []
        result, _ = aggregator.aggregate_with_trace(
            [{"role": "user", "content": "Which direction?"}],
            on_call_complete=lambda: completed.append(True),
        )
        synthesis = client.calls[-1][-1]["content"]
        for answer in ("North", "South", "East"):
            self.assertIn(answer, synthesis)
        self.assertEqual(result, "East")
        self.assertEqual(len(client.calls), 4)
        self.assertEqual(len(completed), 4)

    def test_complementary_checks_keep_first_candidate_and_original_evidence(self):
        aggregator, client = make_aggregator(["A", "B", "C", "D"])
        messages = [{"role": "system", "content": "Return the requested output."},
                    {"role": "user", "content": "Question and complete unique source."}]
        aggregator.aggregate(messages)
        self.assertEqual(client.calls[0], messages)
        self.assertEqual(client.calls[1][:-1], messages)
        self.assertEqual(client.calls[2][:-1], messages)
        self.assertIn("required relationship", client.calls[1][-1]["content"])
        self.assertIn("disqualifying conditions", client.calls[2][-1]["content"])
        self.assertEqual(len(messages), 2)
        self.assertEqual(client.calls[-1][:-1], messages)

    def test_case_sensitive_identifiers_cannot_form_false_majority(self):
        messages = [{"role": "user", "content": "Return the identifier with its original case and punctuation."}]
        aggregator, _ = make_aggregator(["Permit-AB", "permit-ab", "Permit-ZZ", "Permit-ZZ"])
        answer, trace = aggregator.aggregate_with_trace(messages)
        self.assertEqual(answer, "Permit-ZZ")
        self.assertEqual(trace.selection_source, "aggregated_population")
        self.assertNotEqual(aggregator._answer_key("001", messages), aggregator._answer_key("1", messages))
        self.assertNotEqual(aggregator._answer_key("The-A", messages), aggregator._answer_key("The-A.", messages))

    def test_opaque_codes_remain_distinct_without_an_explicit_case_contract(self):
        aggregator, _ = make_aggregator(["P-12AB", "p-12ab", "P-99ZZ", "P-99ZZ"])
        answer, trace = aggregator.aggregate_with_trace([{"role": "user", "content": "Which value applies?"}])
        self.assertEqual(answer, "P-99ZZ")
        self.assertEqual(trace.selection_source, "aggregated_population")
        self.assertNotEqual(aggregator._answer_key("AB001"), aggregator._answer_key("ab001"))

    def test_challenge_development_candidates_and_synthesis_fit_request_budget(self):
        rows = json.loads((Path(__file__).resolve().parents[1] / "data/challenge_qa_dev.json").read_text(encoding="utf-8"))
        for row in rows:
            # Use only the visible task. No oracle, support selection or answer
            # metadata is needed to exercise all four actual request builders.
            prompt = ("Use the context to answer the question. Return only the final answer.\n\n"
                      f"Context:\n{row['context']}\n\nQuestion:\n{row['question']}")
            messages = [{"role": "user", "content": prompt}]
            aggregator, client = make_aggregator(["X" * 160] * 4)
            aggregator.aggregate(messages)
            with self.subTest(item=row["id"]):
                self.assertEqual(len(client.calls), 4)
                for request in client.calls:
                    self.assertLessEqual(request_token_upper_bound(request, 1000), 7600)
                    self.assertIn(row["context"], request[0]["content"])

    def test_json_presentation_does_not_split_votes_but_order_case_and_types_do(self):
        aggregator, _ = make_aggregator([])
        key = aggregator._answer_key
        self.assertEqual(key('["North", "South"]'), key('[ "North","South" ]'))
        self.assertEqual(key('{"a":1,"b":2}'), key('{ "b": 2, "a": 1 }'))
        for first, second in [('["North"]', '["north"]'), ('["A","B"]', '["B","A"]'),
                              ('[1]', '["1"]'), ('[true]', '[1]'), ('["A"]', '["A","A"]')]:
            self.assertNotEqual(key(first), key(second))
        self.assertNotEqual(key('{"a":0,"a":1}'), key('{"a":1}'))
        self.assertNotEqual(key('[NaN]'), key('["nan"]'))
        self.assertNotEqual(key('{"a":0,"a":1}'), key('{"A":1}'))
        self.assertNotEqual(key('[9007199254740992.0]'), key('[9007199254740993.0]'))
        self.assertNotEqual(key('[1e400]'), key('[1e500]'))
        self.assertNotEqual(key('[1e400]'), key('[Infinity]'))

    def test_exact_identifier_list_spacing_retains_case_and_member_order(self):
        messages = [{"role": "user", "content": (
            "Return comma-separated identifiers with their original case and punctuation."
        )}]
        aggregator, _ = make_aggregator([])
        key = lambda value: aggregator._answer_key(value, messages)
        self.assertEqual(key("Key-A, Key-B"), key("Key-A,Key-B"))
        self.assertNotEqual(key("Key-A,Key-B"), key("key-a,key-b"))
        self.assertNotEqual(key("Key-A,Key-B"), key("Key-B,Key-A"))

    def test_exact_wrappers_preserve_identifier_punctuation(self):
        messages = [{"role": "user", "content": "Return the identifier with its original case and punctuation."}]
        aggregator, _ = make_aggregator(["Answer: Key-A.", "Key-A", "Key-Z", "Key-Z"])
        result, trace = aggregator.aggregate_with_trace(messages)
        self.assertEqual(result, "Key-Z")
        self.assertEqual(trace.selection_source, "aggregated_population")
        key = lambda value: aggregator._answer_key(value, messages)
        self.assertEqual(key("Answer: Key-A"), key("Key-A"))
        self.assertEqual(key(r"\boxed{Key-A}"), key("Key-A"))
        self.assertEqual(key("Answer: _Key-A_"), "_Key-A_")
        self.assertNotEqual(key("Answer: Key-A."), key("Key-A"))
        self.assertNotEqual(key("Reasoning. Answer: Key-A"), key("Key-A"))

    def test_ascii_comma_contract_uses_actual_dataset_wording(self):
        messages = [{"role": "user", "content": (
            "Return only the three certificate identifiers separated by ASCII commas. "
            "Preserve their case and punctuation."
        )}]
        aggregator, _ = make_aggregator([])
        key = lambda value: aggregator._answer_key(value, messages)
        self.assertEqual(key("Key-A, Key-B, Key-C"), key("Key-A,Key-B,Key-C"))
        self.assertNotEqual(key("Key-A,Key-B,Key-C"), key("key-a,Key-B,Key-C"))

    def test_comma_spacing_consensus_preserves_requested_list_order(self):
        messages = [{"role": "user", "content": "Return a comma-separated list in order."}]
        aggregator, _ = make_aggregator(["North, South", "North,South", "West,East", "North,East"])
        answer, trace = aggregator.aggregate_with_trace(messages)
        self.assertEqual(aggregator._answer_key(answer, messages), "north,south")
        self.assertEqual(trace.selection_source, "initial_majority_guard")
        self.assertNotEqual(aggregator._answer_key("North,South", messages),
                            aggregator._answer_key("South,North", messages))
        self.assertNotEqual(aggregator._answer_key("North,South", messages),
                            aggregator._answer_key("North,North,South", messages))

    def test_synthesis_preserves_system_and_conversation_without_duplicate_context(self):
        aggregator, client = make_aggregator(["A", "B", "C", "D"])
        original = [
            {"role": "system", "content": "Return JSON."},
            {"role": "user", "content": "A unique long passage."},
            {"role": "assistant", "content": "Previous analysis."},
            {"role": "user", "content": "Now answer the question."},
        ]
        aggregator.aggregate(original)
        self.assertEqual(client.calls[-1][:-1], original)
        self.assertEqual(len(original), 4)
        self.assertNotIn("A unique long passage", client.calls[-1][-1]["content"])

    def test_strict_initial_majority_guards_against_synthesis_regression(self):
        aggregator, _ = make_aggregator(["Answer: 42", r"\boxed{42}", "43", "99"])
        result, trace = aggregator.aggregate_with_trace([{"role": "user", "content": "Compute."}])
        self.assertEqual(aggregator._answer_key(result), "42")
        self.assertEqual(trace.selection_source, "initial_majority_guard")

    def test_plurality_does_not_override_synthesis(self):
        aggregator, _ = make_aggregator(["A", "A", "B", "C", "D", "D"], population_size=5)
        result, trace = aggregator.aggregate_with_trace([{"role": "user", "content": "Choose."}])
        self.assertEqual(result, "D")
        self.assertEqual(trace.selection_source, "aggregated_population")

    def test_tied_half_population_does_not_override_synthesis(self):
        aggregator, _ = make_aggregator(["A", "A", "B", "C", "C"], population_size=4)
        self.assertEqual(aggregator.aggregate([{"role": "user", "content": "Choose."}]), "C")

    def test_dates_with_same_year_are_distinct(self):
        aggregator, _ = make_aggregator([])
        self.assertNotEqual(aggregator._answer_key("August 1944"), aggregator._answer_key("July 1944"))
        self.assertNotEqual(aggregator._answer_key("Apollo 11"), aggregator._answer_key("Gemini 11"))

    def test_units_sign_and_percent_remain_distinct(self):
        aggregator, _ = make_aggregator([])
        for first, second in [("17%", "17"), ("5 km", "5 m"), ("-5", "5")]:
            self.assertNotEqual(aggregator._answer_key(first), aggregator._answer_key(second))
        self.assertNotEqual(
            aggregator._answer_key("1234567890123456789012345678901"),
            aggregator._answer_key("1234567890123456789012345678902"),
        )

    def test_explicit_answers_ignore_reasoning_numbers(self):
        aggregator, _ = make_aggregator([])
        self.assertEqual(aggregator._answer_key("Tried 99. Final answer: **42**"), "42")
        self.assertEqual(aggregator._answer_key(r"First \boxed{7}; corrected \boxed{42}"), "42")
        self.assertEqual(aggregator._answer_key("042.0"), "42")

    def test_answer_wrappers_and_case_do_not_split_votes(self):
        aggregator, _ = make_aggregator([])
        _, count = aggregator._majority_answer(["The Denver Broncos.", "**Denver Broncos**", "denver broncos"])
        self.assertEqual(count, 3)

    def test_empty_outputs_cannot_win_a_vote(self):
        aggregator, _ = make_aggregator([])
        self.assertEqual(aggregator._majority_answer(["", " ", "42"]), ("42", 1))
        with self.assertRaises(ValueError):
            aggregator._majority_answer(["", " "])

    def test_prompt_supports_reasoning_and_original_output_format(self):
        prompt = build_aggregation_prompt("Find x; use a boxed answer.", ["x=3", "x=4"])
        self.assertIn("independently checking", prompt)
        self.assertIn("original request's output format", prompt)
        self.assertIn("Candidate 2:", prompt)

    def test_multiple_rounds_keep_configured_call_budget(self):
        client = ScriptedClient(["A", "B", "C", "D", "E", "F", "F"])
        aggregator = RSAAggregator(
            client=client, population_size=3, aggregation_k=2,
            num_rounds=2, outputs_per_round=2, max_workers=1,
        )
        result, trace = aggregator.aggregate_with_trace([{"role": "user", "content": "Choose."}])
        self.assertEqual(result, "F")
        self.assertEqual([len(round_) for round_ in trace.rounds], [2, 2])
        self.assertEqual(len(client.calls), 7)
        self.assertEqual(trace.method_version, "evidence-consensus-v3")

    def test_trace_preserves_usage_and_actual_backend_without_credentials(self):
        aggregator, client = make_aggregator(["A", "B", "C", "D"])
        client.last_completion_metadata = {"model_name": "model", "backend_label": "groq-2",
                                           "physical_attempts": 1, "prompt_tokens": 10,
                                           "completion_tokens": 2, "attempt_history": []}
        _, trace = aggregator.aggregate_with_trace([{"role": "user", "content": "Choose."}])
        self.assertEqual(len(trace.completions), 4)
        self.assertEqual({entry["backend_label"] for entry in trace.completions}, {"groq-2"})
        self.assertEqual(sum(entry["prompt_tokens"] for entry in trace.completions), 40)
        self.assertTrue(all(entry["success"] for entry in trace.completions))

    def test_failed_aggregation_keeps_partial_completion_accounting(self):
        aggregator, _ = make_aggregator(["A"])
        with self.assertRaises(StopIteration) as raised:
            aggregator.aggregate_with_trace([{"role": "user", "content": "Choose."}])
        completions = raised.exception.aggregation_completions
        self.assertEqual(len(completions), 3)
        self.assertEqual(sum(entry["success"] for entry in completions), 1)


if __name__ == "__main__":
    unittest.main()
