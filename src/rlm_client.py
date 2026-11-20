"""Connect the unmodified RLM runtime to the project's failover client."""

import asyncio
import importlib
import threading
from typing import Any

from rlm.clients.base_lm import BaseLM
from rlm.core.types import ModelUsageSummary, UsageSummary

from src import config
from src.nim_client import NIMClient
from src import inference_accounting

BACKEND_NAME = "thesis_fallback"


class FallbackRLMClient(BaseLM):
    def __init__(
        self,
        model_name: str = config.ACTIVE_MODEL_NAME,
        sampling_args: dict[str, Any] | None = None,
        client: NIMClient | None = None,
        usage_namespace: str = "",
    ) -> None:
        super().__init__(model_name=model_name, sampling_args=sampling_args)
        cap = self.sampling_args.get(
            "max_completion_tokens",
            self.sampling_args.get("max_tokens", config.MODEL_MAX_COMPLETION_TOKENS),
        )
        self.client = client or NIMClient(max_completion_tokens=cap)
        self.usage_namespace = usage_namespace
        self._usage: dict[str, ModelUsageSummary] = {}
        self._usage_lock = threading.Lock()
        self._local = threading.local()

    def completion(
        self, prompt: str | list[dict[str, Any]], model: str | None = None
    ) -> str:
        if model is not None and model != self.model_name:
            raise ValueError("Select a configured RLM client to override the model.")
        if isinstance(prompt, str):
            messages = [{"role": "user", "content": prompt}]
        elif isinstance(prompt, list) and all(isinstance(item, dict) for item in prompt):
            messages = prompt
        else:
            raise ValueError(f"Invalid prompt type: {type(prompt)}")

        try:
            answer = self.client.chat_completion(messages, self.sampling_args.get("temperature"))
        finally:
            inference_accounting.record(self.client.last_completion_metadata)
        usage = self.client.last_completion_metadata
        used_model = usage["model_name"] + self.usage_namespace
        last = ModelUsageSummary(1, usage["prompt_tokens"], usage["completion_tokens"])
        self._local.last_usage = last
        with self._usage_lock:
            total = self._usage.setdefault(used_model, ModelUsageSummary(0, 0, 0))
            total.total_calls += last.total_calls
            total.total_input_tokens += last.total_input_tokens
            total.total_output_tokens += last.total_output_tokens
        return answer

    async def acompletion(
        self, prompt: str | list[dict[str, Any]], model: str | None = None
    ) -> str:
        def complete() -> tuple[str, ModelUsageSummary]:
            answer = self.completion(prompt, model)
            return answer, self.get_last_usage()

        answer, usage = await asyncio.to_thread(complete)
        self._local.last_usage = usage
        return answer

    def get_usage_summary(self) -> UsageSummary:
        with self._usage_lock:
            return UsageSummary(
                {model: ModelUsageSummary(**usage.to_dict()) for model, usage in self._usage.items()}
            )

    def get_last_usage(self) -> ModelUsageSummary:
        return getattr(self._local, "last_usage", ModelUsageSummary(0, 0, 0))


def register_fallback_backend() -> None:
    """Extend RLM's factory in memory; leave all vendor source files intact."""
    runtime = importlib.import_module("rlm.core.rlm")
    previous_factory = runtime.get_client
    if getattr(previous_factory, "_thesis_fallback", False):
        return

    def get_client(backend: str, backend_kwargs: dict[str, Any]) -> BaseLM:
        if backend == BACKEND_NAME:
            return FallbackRLMClient(**backend_kwargs)
        return previous_factory(backend, backend_kwargs)

    get_client._thesis_fallback = True
    runtime.get_client = get_client
