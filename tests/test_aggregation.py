import os
import unittest

os.environ.setdefault("GROQ_API_KEY", "offline-test-key")

from src.aggregator import RSAAggregator
from src.prompts import build_aggregation_prompt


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
        self.assertEqual(trace.method_version, "evidence-consensus-v2")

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
