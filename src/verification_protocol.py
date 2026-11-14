"""Enforce matched, evidence-bearing verification around the unmodified RLM."""

import copy
import importlib
from dataclasses import dataclass, field
from typing import Any

from rlm import RLM
from rlm.core.comms_utils import LMRequest, send_lm_request
from rlm.core.types import RLMIteration
from rlm.environments.local_repl import LocalREPL

from src.nim_client import validate_input_budget

PROTOCOL_VERSION = "evidence-verified-rlm-v2"
ENVIRONMENT_NAME = "evidence_local"
MAX_EVIDENCE_CHARACTERS = 8000


class VerificationError(ValueError):
    pass


def validate_final_answer(answer: str) -> str:
    answer = answer.strip()
    if not answer or "```" in answer or answer.casefold().startswith(("error:", "[error:", "traceback")):
        raise VerificationError("Verifier returned an empty, executable-code, or error answer.")
    return answer


@dataclass
class VerificationProtocol:
    question: str
    context: str
    answer: str | None = None
    attempts: int = 0
    selected_passages: list[str] = field(default_factory=list)
    full_context_fallback: bool = False
    failure: str | None = None
    environment: Any = field(default=None, repr=False)

    def audit(self) -> dict[str, Any]:
        return {
            "verification_protocol": PROTOCOL_VERSION,
            "verification_attempts": self.attempts,
            "rlm_subcalls": int(self.answer is not None),
            "root_verification_used": self.answer is not None and not self.full_context_fallback,
            "full_context_fallback": self.full_context_fallback,
            "selected_full_context": self.selected_passages == [self.context],
            "evidence_selection_source": "full_context_fallback" if self.full_context_fallback else "rlm_selected_passage",
            "evidence_characters": sum(map(len, self.selected_passages)),
            "selected_passages": self.selected_passages,
            "verification_error": self.failure,
        }


class VerifiedLocalREPL(LocalREPL):
    def __init__(self, protocol: VerificationProtocol, **kwargs: Any) -> None:
        self.protocol = protocol
        protocol.environment = self
        super().__init__(**kwargs)
        self.globals["verify"] = self.verify

    def add_context(
        self, context_payload: dict | list | str, context_index: int | None = None
    ) -> int:
        # Avoid the vendor's locale-encoded temporary-file round trip on Windows.
        index = self._context_count if context_index is None else context_index
        self.locals[f"context_{index}"] = copy.deepcopy(context_payload)
        if index == 0:
            self.locals["context"] = self.locals["context_0"]
        self._context_count = max(self._context_count, index + 1)
        return index

    def verify(self, passage: str | list[str]) -> str:
        if self.protocol.answer is not None:
            return self.protocol.answer
        if self.protocol.failure is not None:
            raise VerificationError(self.protocol.failure)
        passages = [passage] if isinstance(passage, str) else passage
        if not isinstance(passages, list) or not passages or not all(isinstance(item, str) and item.strip() for item in passages):
            raise VerificationError("verify requires a nonempty verbatim passage or list of passages.")
        if any(item not in self.protocol.context for item in passages):
            raise VerificationError("Every verification passage must be copied verbatim from context.")
        if sum(map(len, passages)) > MAX_EVIDENCE_CHARACTERS:
            raise VerificationError(f"Select at most {MAX_EVIDENCE_CHARACTERS} evidence characters.")
        prompt = (
            "Answer the question using only the supplied evidence. Resolve the exact entity, date, "
            "quantity or relationship requested. Return only the shortest precise answer, with no "
            "explanation, alternatives, code or extra facts. If evidence is insufficient, return UNKNOWN.\n\n"
            f"Question: {self.protocol.question}\n\nEvidence:\n" + "\n\n".join(passages)
        )
        validate_input_budget([{"role": "user", "content": prompt}])
        self.protocol.selected_passages = passages.copy()
        self.protocol.attempts += 1
        try:
            request = LMRequest(prompt=prompt, depth=self.depth)
            response = send_lm_request(self.lm_handler_address, request)
            if not response.success:
                raise VerificationError(f"Verification request failed: {response.error}")
            answer = validate_final_answer(response.chat_completion.response)
            self._pending_llm_calls.append(response.chat_completion)
            self.protocol.answer = answer
            return answer
        except Exception as exc:
            self.protocol.failure = f"{type(exc).__name__}: {exc}"
            raise

    def fallback_verify(self) -> str:
        if self.protocol.answer is not None:
            return self.protocol.answer
        if self.protocol.failure is not None:
            raise VerificationError(self.protocol.failure)
        self.protocol.full_context_fallback = True
        return self.verify(self.protocol.context)

    def _capture_answer(self, content: Any) -> None:
        self._last_final_answer = self.protocol.answer or self.fallback_verify()

    def _llm_query(self, prompt: str, model: str | None = None) -> str:
        raise VerificationError("Use verify(passage) so the question and verbatim evidence are enforced.")

    def _llm_query_batched(self, prompts: list[str], model: str | None = None) -> list[str]:
        raise VerificationError("Use one verify(passage) call for this evaluation.")

    def _rlm_query(self, prompt: str, model: str | None = None) -> str:
        raise VerificationError("Use one verify(passage) call for this evaluation.")

    def _rlm_query_batched(self, prompts: list[str], model: str | None = None) -> list[str]:
        raise VerificationError("Use one verify(passage) call for this evaluation.")

    def execute_code(self, code: str):
        result = super().execute_code(code)
        # Accept only the actual verifier's answer, including when a plain dict
        # assignment bypasses the vendor environment's answer callback.
        if self.protocol.answer is not None:
            result.final_answer = self.protocol.answer
        elif result.final_answer is not None:
            try:
                result.final_answer = self.fallback_verify()
                result.rlm_calls = self._pending_llm_calls.copy()
            except Exception as exc:
                result.final_answer = None
                result.stderr += f"\n{type(exc).__name__}: {exc}"
        self.globals["verify"] = self.verify
        return result


class VerifiedRLM(RLM):
    def __init__(self, protocol: VerificationProtocol, **kwargs: Any) -> None:
        self.protocol = protocol
        register_verified_environment()
        super().__init__(environment=ENVIRONMENT_NAME, environment_kwargs={"protocol": protocol}, **kwargs)

    def _default_answer(self, message_history, lm_handler) -> str:
        answer = self.protocol.environment.fallback_verify()
        if self.logger:
            self.logger.log(RLMIteration(
                prompt="Protocol fallback: verify the complete context within the same input budget.",
                response=answer, final_answer=answer, code_blocks=[],
            ))
        return answer

    def completion(self, prompt, root_prompt: str | None = None):
        result = super().completion(prompt, root_prompt=root_prompt)
        if self.protocol.answer is None:
            raise VerificationError("RLM completed without successful evidence verification.")
        result.response = validate_final_answer(self.protocol.answer)
        return result


def register_verified_environment() -> None:
    runtime = importlib.import_module("rlm.core.rlm")
    previous = runtime.get_environment
    if getattr(previous, "_thesis_verified", False):
        return

    def get_environment(environment: str, environment_kwargs: dict[str, Any]):
        if environment == ENVIRONMENT_NAME:
            return VerifiedLocalREPL(**environment_kwargs)
        return previous(environment, environment_kwargs)

    get_environment._thesis_verified = True
    runtime.get_environment = get_environment
