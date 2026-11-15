import logging
import math
import re
import threading
import time
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional

from openai import APIConnectionError, OpenAI

from src import config

logger = logging.getLogger(__name__)

Message = dict[str, str]
CompletionSender = Callable[[Sequence[Message], Optional[float]], str]


class InputBudgetError(ValueError):
    """The request exceeds the experiment's explicit input-size budget."""


def request_token_upper_bound(messages: Sequence[Message], completion_tokens: int) -> int:
    """Conservative content byte bound, plus explicit chat framing reserve.

    This is not an exact tokenizer count. Byte-level BPE content tokens cannot
    outnumber UTF-8 bytes; the framing reserve covers these plain chat messages.
    """
    return sum(len(str(message.get("content", "")).encode("utf-8")) + 64
               for message in messages) + completion_tokens


def validate_input_budget(
    messages: Sequence[Message],
    max_input_characters: int = config.MODEL_MAX_INPUT_CHARACTERS,
) -> None:
    if max_input_characters < 0:
        raise ValueError("MODEL_MAX_INPUT_CHARACTERS must be non-negative.")
    size = sum(len(str(message.get("content", ""))) + 32 for message in messages)
    if max_input_characters and size > max_input_characters:
        raise InputBudgetError(
            f"Request has {size} input characters including message overhead; "
            f"the experiment budget is {max_input_characters}. Reduce context/evidence "
            "or select a larger explicit budget. Character counts are not exact tokens."
        )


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
    Groq keys, then NIM as a last resort. Account errors switch immediately;
    transient rate limits and availability errors retry before switching.
    Invalid requests raise immediately instead of spending the remaining keys.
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
        max_input_characters: int = config.MODEL_MAX_INPUT_CHARACTERS,
        max_request_token_bound: int = config.MODEL_MAX_REQUEST_TOKEN_BOUND,
        sender: Optional[CompletionSender] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._backends = self._resolve_backends(
            fallback_chain, api_key, base_url, model_name, extra_body
        )
        if not self._backends:
            raise ValueError("At least one backend is required.")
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
        if max_completion_tokens < 1 or max_backoff_seconds < 0:
            raise ValueError("Completion budget must be positive and backoff non-negative.")
        if max_request_token_bound < 0:
            raise ValueError("Request token bound must be non-negative.")

        self.max_completion_tokens = max_completion_tokens
        self.max_input_characters = max_input_characters
        self.max_request_token_bound = max_request_token_bound
        self.min_request_interval_seconds = min_request_interval_seconds
        self.max_retries = max_retries
        self.initial_backoff_seconds = initial_backoff_seconds
        self.backoff_multiplier = backoff_multiplier
        self.max_backoff_seconds = max_backoff_seconds
        self._clients = [
            OpenAI(api_key=backend["api_key"], base_url=backend["base_url"], max_retries=0)
            for backend in self._backends
        ]
        self._active_backend_index = 0
        self._backend_lock = threading.Lock()
        self._request_state = threading.local()
        self._semaphore = threading.BoundedSemaphore(max_concurrency)
        self._pace_lock = threading.Lock()
        self._next_request_time = 0.0
        self._sender = sender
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
        self._request_state.metadata = {}
        self._request_state.attempt_history = []
        try:
            validate_input_budget(messages, self.max_input_characters)
            bound = request_token_upper_bound(messages, self.max_completion_tokens)
            if self.max_request_token_bound and bound > self.max_request_token_bound:
                raise InputBudgetError(
                    f"Conservative request bound {bound} exceeds {self.max_request_token_bound}; "
                    "includes UTF-8 bytes, message framing, and reserved completion. "
                    "No evidence was truncated and no API request was sent."
                )
            answer = self._call_with_retry(messages, temperature)
            self._request_state.metadata["success"] = True
            return answer
        finally:
            self._request_state.metadata["physical_attempts"] = len(self._request_state.attempt_history)
            self._request_state.metadata["attempt_history"] = list(self._request_state.attempt_history)

    @property
    def last_completion_metadata(self) -> dict[str, Any]:
        """Usage and actual backend for the last success in the calling thread."""
        return dict(getattr(self._request_state, "metadata", {}))

    def _call_with_retry(
        self,
        messages: Sequence[Message],
        temperature: Optional[float],
    ) -> str:
        backoff_seconds = self.initial_backoff_seconds
        attempt = 0
        previous_backend_index = None
        request_backend_index = None

        def advance_backend(index: int, request_local: bool = False) -> bool:
            nonlocal request_backend_index
            if request_local or request_backend_index is not None:
                if index + 1 >= len(self._backends):
                    return False
                request_backend_index = index + 1
                return True
            return self._advance_backend(index)

        def next_label() -> str:
            index = request_backend_index if request_backend_index is not None else self._active_backend_index
            return self._backends[index]["label"]

        while True:
            try:
                with self._semaphore:
                    self._wait_for_request_slot()
                    # Pin the backend after waiting so concurrent failover cannot
                    # attribute this request's error to another backend.
                    with self._backend_lock:
                        backend_index = request_backend_index if request_backend_index is not None else self._active_backend_index
                    if previous_backend_index != backend_index:
                        attempt = 0
                        backoff_seconds = self.initial_backoff_seconds
                        previous_backend_index = backend_index
                    backend_label = self._backends[backend_index]["label"]
                    event = {"backend_label": backend_label, "model_name": self._backends[backend_index]["model_name"], "success": False}
                    self._request_state.attempt_history.append(event)
                    self._request_state.metadata = {}
                    if self._sender is not None:
                        answer = self._sender(messages, temperature)
                        self._request_state.metadata.update(model_name=event["model_name"], backend_label=backend_label)
                    else:
                        answer = self._send_completion(messages, temperature, backend_index)
                    event["success"] = True
                    event.update({key: self._request_state.metadata.get(key, 0) for key in ("prompt_tokens", "completion_tokens", "total_tokens")})
                    return answer
            except Exception as exc:
                if "event" in locals():
                    event.update(error_type=type(exc).__name__, status_code=getattr(exc, "status_code", None),
                                 error_code=self._provider_error_code(exc))
                    event.update({key: self._request_state.metadata[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens") if key in self._request_state.metadata})
                immediate_fallback = self._needs_immediate_fallback(exc)
                if not immediate_fallback and not self._is_retryable_error(exc):
                    raise

                attempt += 1
                # A provider-reported quota exhaustion will not recover after
                # exponential backoff. Move to the separately authorized
                # provider immediately; transient 429s still use normal retry.
                if immediate_fallback:
                    if not advance_backend(backend_index, request_local=getattr(exc, "status_code", None) == 413):
                        raise
                    logger.warning(
                        "Backend %r is unavailable (%s); switching immediately to %r.",
                        backend_label,
                        type(exc).__name__,
                        next_label(),
                    )
                    attempt = 0
                    backoff_seconds = self.initial_backoff_seconds
                    continue

                if attempt <= self.max_retries:
                    wait_seconds = self._retry_wait_seconds(exc, backoff_seconds)
                    if wait_seconds > self.max_backoff_seconds:
                        if self._is_tool_generation_error(exc):
                            raise
                        if not advance_backend(backend_index):
                            raise
                        logger.warning("Backend %r requires a wait above the retry budget; switching backend.", backend_label)
                        attempt = 0
                        backoff_seconds = self.initial_backoff_seconds
                        continue
                    logger.warning(
                        "%s; retrying in %.2f seconds after attempt %s on backend %r.",
                        type(exc).__name__,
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
                if self._is_tool_generation_error(exc):
                    raise
                if not advance_backend(backend_index):
                    raise

                logger.warning(
                    "Backend %r exhausted after %s attempts (%s); switching to backend %r.",
                    backend_label,
                    attempt,
                    type(exc).__name__,
                    next_label(),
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
        backend_index: Optional[int] = None,
    ) -> str:
        if backend_index is None:
            backend_index = self._active_backend_index
        backend = self._backends[backend_index]
        client = self._clients[backend_index]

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
        usage = getattr(response, "usage", None)
        self._request_state.metadata = {
            "model_name": getattr(response, "model", None) or backend["model_name"],
            "backend_label": backend["label"],
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
            "total_tokens": getattr(usage, "total_tokens", 0) or 0,
            "finish_reason": getattr(response.choices[0], "finish_reason", None)
            if getattr(response, "choices", None) else None,
        }
        return self._extract_text(response)

    def _extract_text(self, response: Any) -> str:
        choices = getattr(response, "choices", None)
        if not choices:
            raise EmptyResponseError("Response did not include choices.")

        finish_reason = getattr(choices[0], "finish_reason", None)
        if finish_reason == "length":
            # Retain usage for the failed physical attempt, then use the same
            # bounded retry policy as empty responses. Partial text cannot vote.
            raise EmptyResponseError("Incomplete response (finish_reason='length').")
        if finish_reason in {"content_filter", "tool_calls", "function_call"}:
            raise ValueError(f"Unsupported answer completion (finish_reason={finish_reason!r}).")

        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if not content or not str(content).strip():
            finish_reason = getattr(choices[0], "finish_reason", "unknown")
            raise EmptyResponseError(
                f"Response had no message content (finish_reason={finish_reason!r}); "
                "likely the model spent its whole token budget on hidden reasoning."
            )

        return str(content)

    def _is_retryable_error(self, exc: Exception) -> bool:
        status_code = getattr(exc, "status_code", None)
        return (
            isinstance(exc, (EmptyResponseError, APIConnectionError))
            or self._is_tool_generation_error(exc)
            or self._is_rate_limit_error(exc)
            or status_code in {408, 409, 498}
            or (isinstance(status_code, int) and status_code >= 500)
        )

    def _provider_error_code(self, exc: Exception) -> Optional[str]:
        code = getattr(exc, "code", None)
        body = getattr(exc, "body", None)
        if not code and isinstance(body, dict):
            detail = body.get("error", body)
            if isinstance(detail, dict):
                code = detail.get("code")
        return code if isinstance(code, str) else None

    def _is_tool_generation_error(self, exc: Exception) -> bool:
        # Resample Groq's rejected hallucinated tool output, not malformed
        # requests. Changing credentials cannot repair a generation failure.
        if getattr(exc, "status_code", None) != 400:
            return False
        if self._provider_error_code(exc) == "tool_use_failed":
            return True
        body = getattr(exc, "body", None)
        detail = body.get("error", body) if isinstance(body, dict) else None
        return (
            isinstance(detail, dict)
            and detail.get("type") == "invalid_request_error"
            and str(detail.get("message", "")).rstrip(".") == "Tool choice is none, but model called a tool"
        )

    def _needs_immediate_fallback(self, exc: Exception) -> bool:
        # Account credentials, billing and backend request limits can differ
        # across paid accounts. Retrying the same backend cannot fix these.
        return getattr(exc, "status_code", None) in {401, 402, 403, 404, 410, 413} or self._is_quota_exhausted(exc)

    def _is_rate_limit_error(self, exc: Exception) -> bool:
        status_code = getattr(exc, "status_code", None)
        if status_code == 413:
            # Avoid retrying oversized requests on the same account; another
            # configured account may have a higher limit.
            return False
        if status_code == 429:
            return True

        error_code = getattr(exc, "code", None)
        return error_code == "rate_limit_exceeded"

    def _is_quota_exhausted(self, exc: Exception) -> bool:
        """Recognize permanent provider quota messages without treating ordinary
        short-window rate limiting as permanent exhaustion."""
        message = str(exc).lower()
        quota_markers = (
            "daily limit",
            "daily quota",
            "monthly limit",
            "monthly quota",
            "quota exhausted",
            "credits exhausted",
            "insufficient credits",
            "insufficient_quota",
            "billing_hard_limit_reached",
            "spend limit",
            "spending limit",
            "tokens per day",
            "requests per day",
            "(tpd)",
            "(rpd)",
        )
        code = getattr(exc, "code", None)
        return code in {"insufficient_quota", "billing_hard_limit_reached"} or any(marker in message for marker in quota_markers)

    def _retry_wait_seconds(self, exc: Exception, fallback_seconds: float) -> float:
        # Prefer provider headers, then Groq's textual duration, to avoid
        # retrying before its rate limiter has cleared.
        suggested = self._parse_suggested_wait_seconds(exc)
        if suggested is not None:
            return suggested + 0.5
        return min(fallback_seconds, self.max_backoff_seconds)

    def _parse_suggested_wait_seconds(self, exc: Exception) -> Optional[float]:
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", {})
        for header, multiplier in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
            value = headers.get(header)
            if value is None:
                continue
            try:
                seconds = float(value) * multiplier
                if math.isfinite(seconds) and seconds >= 0:
                    return seconds
            except (ValueError, TypeError):
                if header == "retry-after":
                    try:
                        deadline = parsedate_to_datetime(value)
                        return max(0.0, (deadline - datetime.now(timezone.utc)).total_seconds())
                    except (ValueError, TypeError, OverflowError):
                        pass
        match = re.search(r"try again in\s+((?:[\d.]+\s*[hms]\s*)+)", str(exc), re.IGNORECASE)
        if not match:
            return None
        try:
            units = {"h": 3600, "m": 60, "s": 1}
            seconds = sum(float(value) * units[unit.lower()] for value, unit in re.findall(r"([\d.]+)\s*([hms])", match.group(1), re.IGNORECASE))
            return seconds if math.isfinite(seconds) else None
        except ValueError:
            return None
