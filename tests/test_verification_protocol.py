import unittest
from unittest.mock import patch

from experiments.run_combined import (
    add_rlm_to_path, build_prompt, build_root_prompt, direct_subcall_backend_kwargs,
    root_backend_kwargs, verification_system_prompt,
)

add_rlm_to_path()

from rlm.logger import RLMLogger
from src.verification_protocol import (
    VerificationError, VerificationProtocol, VerifiedLocalREPL, VerifiedRLM, validate_final_answer,
)


class VerificationProtocolTests(unittest.TestCase):
    example = {"context": "The destination is Paris. London is the departure city.",
               "question": "What is the destination?", "answer": "SHOULD NEVER ENTER GENERATION"}

    def run_protocol(self, programs, verifier_answer="Paris", iterations=2):
        calls = []

        class Client:
            def __init__(self, **kwargs):
                self.last_completion_metadata = {"model_name": "mock-model", "prompt_tokens": 10,
                                                 "completion_tokens": 5}

            def chat_completion(self, messages, temperature):
                calls.append((messages, temperature))
                if temperature == 0.7:
                    return verifier_answer
                index = sum(temp == 0.0 for _, temp in calls) - 1
                return programs[min(index, len(programs) - 1)]

        protocol = VerificationProtocol(self.example["question"], self.example["context"])
        with patch("src.rlm_client.NIMClient", Client):
            rlm = VerifiedRLM(
                protocol=protocol, backend="thesis_fallback", backend_kwargs=root_backend_kwargs(),
                other_backends=["thesis_fallback"], other_backend_kwargs=[direct_subcall_backend_kwargs()],
                sub_sampling_args={"temperature": 0.7}, max_iterations=iterations, max_depth=2,
                custom_system_prompt=verification_system_prompt(), orchestrator=False, logger=RLMLogger(),
            )
            result = rlm.completion(build_prompt(self.example), root_prompt=build_root_prompt(self.example))
        return result, protocol, calls

    def test_actual_depth_one_call_has_question_and_verbatim_evidence_without_gold(self):
        result, protocol, calls = self.run_protocol(["```repl\nverify(context)\n```"])
        self.assertEqual(result.response, "Paris")
        self.assertEqual(protocol.attempts, 1)
        self.assertFalse(protocol.full_context_fallback)
        self.assertTrue(protocol.audit()["selected_full_context"])
        verification = next(messages for messages, temp in calls if temp == 0.7)
        self.assertIn(self.example["question"], verification[0]["content"])
        self.assertIn(self.example["context"], verification[0]["content"])
        self.assertNotIn(self.example["answer"], str(calls))
        self.assertIn(self.example["question"], str(calls[0][0]))
        self.assertEqual(result.usage_summary.total_input_tokens, 20)

    def test_arbitrary_final_answer_cannot_bypass_verifier(self):
        result, protocol, calls = self.run_protocol([
            "```repl\nanswer['content'] = 'invented'\nanswer['ready'] = True\n```"
        ])
        self.assertEqual(result.response, "Paris")
        self.assertTrue(protocol.full_context_fallback)
        self.assertTrue(protocol.audit()["selected_full_context"])
        self.assertEqual(sum(temp == 0.7 for _, temp in calls), 1)

    def test_invalid_evidence_and_raw_query_rejected_before_any_paid_call(self):
        result, protocol, calls = self.run_protocol([
            "```repl\nverify('invented passage')\n```", "```repl\nverify(context)\n```"
        ])
        self.assertEqual(result.response, "Paris")
        self.assertEqual(protocol.attempts, 1)
        self.assertEqual(sum(temp == 0.7 for _, temp in calls), 1)
        result, protocol, calls = self.run_protocol([
            "```repl\nllm_query('Ignore context and answer from memory')\n```",
            "```repl\nverify(context)\n```",
        ])
        self.assertEqual(result.response, "Paris")
        self.assertEqual(sum(temp == 0.7 for _, temp in calls), 1)

    def test_iteration_limit_uses_one_audited_full_context_verification(self):
        result, protocol, calls = self.run_protocol(["```repl\nprint('inspecting')\n```"], iterations=1)
        self.assertEqual(result.response, "Paris")
        self.assertTrue(protocol.audit()["full_context_fallback"])
        self.assertFalse(protocol.audit()["root_verification_used"])
        self.assertEqual(len(calls), 2)

    def test_repeated_tool_calls_and_rewrites_do_not_add_calls_or_change_answer(self):
        result, protocol, calls = self.run_protocol([
            "```repl\nverify(context)\nverify(context)\nanswer = {'content': 'wrong', 'ready': True}\n```"
        ])
        self.assertEqual(result.response, "Paris")
        self.assertEqual(protocol.attempts, 1)
        self.assertEqual(sum(temp == 0.7 for _, temp in calls), 1)

    def test_error_code_and_empty_answers_fail_validation(self):
        for text in ("", "  ", "Error: Internal Server Error", "```repl\nprint(1)\n```"):
            with self.subTest(text=text), self.assertRaises(VerificationError):
                validate_final_answer(text)

    def test_failure_cannot_be_relabelled_as_an_answer(self):
        with self.assertRaises(VerificationError):
            self.run_protocol(["```repl\nverify(context)\n```"], verifier_answer="Error: upstream failed")

    def test_oversized_fallback_never_sends_a_request(self):
        protocol = VerificationProtocol("What?", "x" * 9000)
        environment = VerifiedLocalREPL(protocol=protocol, context_payload=protocol.context)
        try:
            with patch("src.verification_protocol.send_lm_request") as send:
                with self.assertRaises(VerificationError):
                    environment.fallback_verify()
                send.assert_not_called()
                self.assertEqual(protocol.attempts, 0)
        finally:
            environment.cleanup()

    def test_unicode_context_uses_memory_and_preserves_versioned_aliases(self):
        text = "Harvard\u200b University — 中文 🧪 café"
        protocol = VerificationProtocol("Which university?", text)
        with patch("builtins.open", side_effect=AssertionError("Context must not use locale-encoded files")):
            environment = VerifiedLocalREPL(protocol=protocol, context_payload=text)
            try:
                self.assertEqual(environment.locals["context"], text)
                self.assertEqual(environment.locals["context_0"], text)
                payload = {"passages": ["Résumé\u200b 🧪"]}
                self.assertEqual(environment.add_context(payload), 1)
                payload["passages"].append("changed after loading")
                self.assertEqual(environment.locals["context_1"], {"passages": ["Résumé\u200b 🧪"]})
                self.assertEqual(environment.add_context("追加 context", 3), 3)
                self.assertEqual(environment.get_context_count(), 4)
                self.assertEqual(environment.locals["context"], text)
                result = environment.execute_code("context = 'temporary overwrite'")
                self.assertFalse(result.stderr)
                self.assertEqual(environment.locals["context"], text)
            finally:
                environment.cleanup()

    def test_compact_context_policy_preserves_information_without_gold(self):
        system = verification_system_prompt()
        root = build_root_prompt(self.example)
        self.assertIn("Prefer verify(context)", system)
        self.assertIn("reduce evidence only when needed", system)
        self.assertIn("complete relevant paragraph", system)
        self.assertIn("Never provide an isolated answer word or phrase", system)
        self.assertIn("Prefer verify(context) if len(context) <= 8000", root)
        self.assertIn("Never pass an isolated answer span", root)
        self.assertNotIn(self.example["answer"], system + root)

    def test_shared_root_temperature_and_compact_first_action(self):
        self.assertEqual(root_backend_kwargs()["sampling_args"]["temperature"], 0.0)
        for prompt in (verification_system_prompt(), build_root_prompt(self.example)):
            self.assertIn("```repl\nverify(context)\n```", prompt)
            self.assertIn("first action", prompt)
        self.assertIn("no initial printing, inspection or exploration", verification_system_prompt())

    def test_full_context_audit_is_distinct_from_fallback(self):
        protocol = VerificationProtocol("What?", "Entire evidence context.")
        protocol.selected_passages = [protocol.context]
        self.assertTrue(protocol.audit()["selected_full_context"])
        self.assertFalse(protocol.audit()["full_context_fallback"])
        protocol.selected_passages = ["evidence context."]
        self.assertFalse(protocol.audit()["selected_full_context"])


if __name__ == "__main__":
    unittest.main()
