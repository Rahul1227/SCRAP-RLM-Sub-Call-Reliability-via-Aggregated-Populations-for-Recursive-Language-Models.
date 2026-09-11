import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any, Optional

from openai import OpenAI

from src import config

logger = logging.getLogger(__name__)

Message = dict[str, str]
CompletionSender = Callable[[Sequence[Message], Optional[float]], str]


class EmptyResponseError(ValueError):
    """Raised when a response has no usable message content. Reasoning models
    (GPT-OSS on Groq) can spend their whole output budget on hidden reasoning
    and never emit a final answer on hard problems -- this is retried like a
    rate limit, since it's often transient across resampled attempts."""


class NIMClient:
    """Thin OpenAI-compatible client with throttling, retry, and multi-backend
    failover. Despite the name, this works with any OpenAI-compatible endpoint.

    By default it walks config.FALLBACK_CHAIN: the active provider first (Groq
    or NVIDIA NIM per config.MODEL_PROVIDER), then any additional configured
    Groq keys, then NIM as a last resort. When a backend's retries are
    exhausted on a rate-limit / quota error, the client fails over to the next
    backend in the chain and keeps going; it only raises once every backend in
    the chain has been exhausted.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        extra_body: Optional[dict[str, Any]] = None,
        fallback_chain: Optional[Sequence[dict[str, Any]]] = None,
        max_completion_tokens: int = config.MODEL_MAX_COMPLETION_TOKENS,
        max_concurrency: int = config.NIM_MAX_CONCURRENCY,
        min_request_interval_seconds: float = config.NIM_MIN_REQUEST_INTERVAL_SECONDS,
        max_retries: int = config.NIM_MAX_RETRIES,
        initial_backoff_seconds: float = config.NIM_INITIAL_BACKOFF_SECONDS,
        backoff_multiplier: float = config.NIM_BACKOFF_MULTIPLIER,
        max_backoff_seconds: float = config.NIM_MAX_BACKOFF_SECONDS,
        sender: Optional[CompletionSender] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._backends = self._resolve_backends(
            fallback_chain, api_key, base_url, model_name, extra_body
        )
        for backend in self._backends:
            if not backend.get("api_key"):
                raise ValueError(
                    f"Backend {backend.get('label')!r} has no API key configured."
                )
        if max_concurrency < 1:
            raise ValueError("NIM_MAX_CONCURRENCY must be at least 1.")
        if max_retries < 0:
            raise ValueError("NIM_MAX_RETRIES must be non-negative.")
        if min_request_interval_seconds < 0:
            raise ValueError("NIM_MIN_REQUEST_INTERVAL_SECONDS must be non-negative.")

        self.max_completion_tokens = max_completion_tokens
        self.min_request_interval_seconds = min_request_interval_seconds
        self.max_retries = max_retries
        self.initial_backoff_seconds = initial_backoff_seconds
        self.backoff_multiplier = backoff_multiplier
        self.max_backoff_seconds = max_backoff_seconds
        self._clients = [
            OpenAI(api_key=backend["api_key"], base_url=backend["base_url"])
            for backend in self._backends
        ]
        self._active_backend_index = 0
        self._backend_lock = threading.Lock()
        self._semaphore = threading.BoundedSemaphore(max_concurrency)
        self._pace_lock = threading.Lock()
        self._next_request_time = 0.0
        self._sender = sender or self._send_completion
        self._sleep = sleep

    def _resolve_backends(
        self,
        fallback_chain: Optional[Sequence[dict[str, Any]]],
        api_key: Optional[str],
        base_url: Optional[str],
        model_name: Optional[str],
        extra_body: Optional[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if fallback_chain is not None:
            return list(fallback_chain)

        if api_key is not None or base_url is not None or model_name is not None:
            # Explicit single-backend override -- preserves the old behavior
            # exactly (no automatic key rotation) for any caller that pins its
            # own credentials instead of using the configured chain.
            return [
                {
                    "label": "custom",
                    "api_key": api_key if api_key is not None else config.ACTIVE_API_KEY,
                    "base_url": base_url if base_url is not None else config.ACTIVE_BASE_URL,
                    "model_name": model_name if model_name is not None else config.ACTIVE_MODEL_NAME,
                    "extra_body": extra_body if extra_body is not None else config.ACTIVE_EXTRA_BODY,
                }
            ]

        return list(config.FALLBACK_CHAIN)

    @property
    def model_name(self) -> str:
        """Model name of the currently active backend (for logging/introspection)."""
        return self._backends[self._active_backend_index]["model_name"]

    @property
    def extra_body(self) -> Optional[dict[str, Any]]:
        """Extra body of the currently active backend (for logging/introspection)."""
        return self._backends[self._active_backend_index]["extra_body"]

    def chat_completion(
        self,
        messages: Sequence[Message],
        temperature: Optional[float] = None,
    ) -> str:
        return self._call_with_retry(messages, temperature)

    def _call_with_retry(
        self,
        messages: Sequence[Message],
        temperature: Optional[float],
    ) -> str:
        backoff_seconds = self.initial_backoff_seconds
        attempt = 0

        while True:
            backend_index = self._active_backend_index
            backend_label = self._backends[backend_index]["label"]
            try:
                with self._semaphore:
                    self._wait_for_request_slot()
                    return self._sender(messages, temperature)
            except Exception as exc:
                if not self._is_retryable_error(exc):
                    raise

                attempt += 1
                if attempt <= self.max_retries:
                    wait_seconds = self._retry_wait_seconds(exc, backoff_seconds)
                    logger.warning(
                        "%s; retrying in %.2f seconds after attempt %s on backend %r.",
                        exc,
                        wait_seconds,
                        attempt,
                        backend_label,
                    )
                    self._sleep(wait_seconds)
                    backoff_seconds = min(
                        backoff_seconds * self.backoff_multiplier,
                        self.max_backoff_seconds,
                    )
                    continue

                # Retries exhausted on this backend (limit hit) -- fail over to
                # the next configured backend if one exists, instead of raising.
                if not self._advance_backend(backend_index):
                    raise

                logger.warning(
                    "Backend %r exhausted after %s attempts (%s); switching to backend %r.",
                    backend_label,
                    attempt,
                    exc,
                    self._backends[self._active_backend_index]["label"],
                )
                attempt = 0
                backoff_seconds = self.initial_backoff_seconds

    def _advance_backend(self, current_index: int) -> bool:
        """Moves the shared active-backend pointer past current_index, if there
        is a next backend. Safe to call from multiple threads: whichever thread
        gets here first advances the pointer, and later callers just see it has
        already moved on."""
        with self._backend_lock:
            if current_index + 1 >= len(self._backends):
                return False
            if self._active_backend_index == current_index:
                self._active_backend_index = current_index + 1
            return True

    def _wait_for_request_slot(self) -> None:
        with self._pace_lock:
            now = time.monotonic()
            wait_seconds = max(0.0, self._next_request_time - now)
            if wait_seconds:
                self._sleep(wait_seconds)

            self._next_request_time = (
                time.monotonic() + self.min_request_interval_seconds
            )

    def _send_completion(
        self,
        messages: Sequence[Message],
        temperature: Optional[float],
    ) -> str:
        backend = self._backends[self._active_backend_index]
        client = self._clients[self._active_backend_index]

        kwargs: dict[str, Any] = {
            "model": backend["model_name"],
            "messages": list(messages),
            "max_completion_tokens": self.max_completion_tokens,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if backend["extra_body"]:
            kwargs["extra_body"] = backend["extra_body"]

        response = client.chat.completions.create(**kwargs)
        return self._extract_text(response)

    def _extract_text(self, response: Any) -> str:
        choices = getattr(response, "choices", None)
        if not choices:
            raise EmptyResponseError("Response did not include choices.")

        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if not content:
            finish_reason = getattr(choices[0], "finish_reason", "unknown")
            raise EmptyResponseError(
                f"Response had no message content (finish_reason={finish_reason!r}); "
                "likely the model spent its whole token budget on hidden reasoning."
            )

        return str(content)

    def _is_retryable_error(self, exc: Exception) -> bool:
        return isinstance(exc, EmptyResponseError) or self._is_rate_limit_error(exc)

    def _is_rate_limit_error(self, exc: Exception) -> bool:
        status_code = getattr(exc, "status_code", None)
        if status_code == 413:
            # "Request too large" -- the prompt + max_completion_tokens for THIS
            # request exceeds the org's per-minute token ceiling. Groq labels
            # this with the same error code as a real 429, but it is not
            # transient: the identical request will fail identically on every
            # retry and on every backend in the fallback chain, since it's a
            # fixed per-request limit, not a quota that recovers over time.
            # The only real fix is a smaller max_completion_tokens.
            return False
        if status_code == 429:
            return True

        error_code = getattr(exc, "code", None)
        return error_code == "rate_limit_exceeded"

    def _retry_wait_seconds(self, exc: Exception, fallback_seconds: float) -> float:
        # Groq embeds the authoritative wait time as text inside the error
        # message ("Please try again in 6.21s"), not as a structured attribute
        # openai's SDK exposes -- the old getattr(exc, "retry_after", None)
        # check never actually found anything, so every retry fell back to
        # blind exponential backoff and could fire before Groq's own rate
        # limiter had actually cleared, hitting the same 429 again.
        suggested = self._parse_suggested_wait_seconds(exc)
        if suggested is not None:
            return min(suggested + 0.5, self.max_backoff_seconds)
        return fallback_seconds

    def _parse_suggested_wait_seconds(self, exc: Exception) -> Optional[float]:
        match = re.search(r"try again in\s+([\d.]+)s", str(exc), re.IGNORECASE)
        if not match:
            return None
        try:
            return float(match.group(1))
        except ValueError:
            return None
