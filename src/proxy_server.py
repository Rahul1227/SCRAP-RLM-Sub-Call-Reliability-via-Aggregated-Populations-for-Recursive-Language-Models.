import logging
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src import config
from src.aggregator import RSAAggregator
from src.nim_client import InputBudgetError, Message


class ChatCompletionRequest(BaseModel):
    model: Optional[str] = None
    messages: list[Message]
    temperature: Optional[float] = None
    stream: bool = False


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatChoice(BaseModel):
    index: int
    message: ChatMessage
    finish_reason: str = "stop"


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = Field(default="chat.completion")
    created: int
    model: str
    choices: list[ChatChoice]
    usage: Usage
    aggregation: Optional[dict[str, Any]] = None


app = FastAPI(title="RLM RSA Aggregation Proxy")
aggregator = RSAAggregator()
logger = logging.getLogger("proxy_server")


class ProxyTelemetry:
    """In-process accounting for a single sequential evaluation run.

    RLM sees one OpenAI-compatible response per sub-call, while the proxy makes
    several upstream calls. Keeping these counters separately prevents the
    combined condition from being reported as if it had the cost of one call.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.requests = 0
            self.upstream_calls = 0
            self.failures = 0
            self.elapsed_seconds = 0.0
            self.physical_attempts = 0
            self.logical_calls_including_failed = 0
            self.reported_prompt_tokens = 0
            self.reported_completion_tokens = 0
            self.backend_calls: dict[str, int] = {}

    def record_success(self, upstream_calls: int, elapsed_seconds: float, completions: Optional[list[dict]] = None) -> None:
        with self._lock:
            self.requests += 1
            self.upstream_calls += upstream_calls
            self.elapsed_seconds += elapsed_seconds
            self._record_completions(completions or [])

    def record_failure(self, elapsed_seconds: float, completions: Optional[list[dict]] = None) -> None:
        with self._lock:
            self.requests += 1
            self.failures += 1
            self.elapsed_seconds += elapsed_seconds
            self._record_completions(completions or [])

    def _record_completions(self, completions: list[dict]) -> None:
        self.logical_calls_including_failed += len(completions)
        for completion in completions:
            attempts = completion.get("attempt_history", [])
            self.physical_attempts += completion.get("physical_attempts", len(attempts))
            for attempt in attempts:
                label = f"{attempt.get('backend_label', 'unknown')}:{attempt.get('model_name', 'unknown')}"
                self.backend_calls[label] = self.backend_calls.get(label, 0) + 1
                self.reported_prompt_tokens += attempt.get("prompt_tokens", 0)
                self.reported_completion_tokens += attempt.get("completion_tokens", 0)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "requests": self.requests,
                "upstream_calls": self.upstream_calls,
                "failures": self.failures,
                "elapsed_seconds": round(self.elapsed_seconds, 6),
                "physical_attempts": self.physical_attempts,
                "logical_calls_including_failed": self.logical_calls_including_failed,
                "reported_prompt_tokens": self.reported_prompt_tokens,
                "reported_completion_tokens": self.reported_completion_tokens,
                "backend_calls": dict(self.backend_calls),
            }


telemetry = ProxyTelemetry()


def configure_logging() -> None:
    log_dir = Path(config.RESULTS_LOG_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "proxy_server.log"),
            logging.StreamHandler(),
        ],
    )


@app.on_event("startup")
def startup() -> None:
    configure_logging()
    logger.info("Proxy server started.")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    """Return proxy-only counters for audit, never model-token estimates."""
    return telemetry.snapshot()


@app.post("/metrics/reset")
def reset_metrics() -> dict[str, Any]:
    telemetry.reset()
    return telemetry.snapshot()


@app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
def chat_completions(request: ChatCompletionRequest) -> ChatCompletionResponse:
    if request.stream:
        raise HTTPException(status_code=400, detail="Streaming is not supported.")

    request_id = f"chatcmpl-{uuid.uuid4().hex}"
    logger.info("Proxy request %s received with %s messages.", request_id, len(request.messages))

    started = time.monotonic()
    try:
        answer, trace = aggregator.aggregate_with_trace(request.messages)
    except Exception as exc:
        telemetry.record_failure(time.monotonic() - started, getattr(exc, "aggregation_completions", []))
        logger.exception("Proxy request %s failed.", request_id)
        code = 400 if isinstance(exc, InputBudgetError) else 502
        raise HTTPException(status_code=code, detail=f"Aggregation failed: {type(exc).__name__}. See proxy log.") from exc

    upstream_calls = len(trace.initial_candidates) + sum(len(round_) for round_ in trace.rounds)
    telemetry.record_success(upstream_calls, time.monotonic() - started, trace.completions)

    logger.info("Proxy request %s completed.", request_id)
    response = build_response(request_id, request.model, request.messages, answer)
    attempts = [attempt for completion in trace.completions for attempt in completion.get("attempt_history", [])]
    if attempts:
        response.usage = Usage(
            prompt_tokens=sum(attempt.get("prompt_tokens", 0) for attempt in attempts),
            completion_tokens=sum(attempt.get("completion_tokens", 0) for attempt in attempts),
            total_tokens=sum(attempt.get("total_tokens", 0) for attempt in attempts),
        )
    response.aggregation = {"method_version": trace.method_version, "selection_source": trace.selection_source,
                            "completions": trace.completions, "usage_source": "provider_reported" if attempts else "word_count_estimate"}
    return response


def build_response(
    request_id: str,
    request_model: Optional[str],
    messages: list[Message],
    answer: str,
) -> ChatCompletionResponse:
    usage = estimate_usage(messages, answer)
    return ChatCompletionResponse(
        id=request_id,
        created=int(time.time()),
        model=request_model or config.ACTIVE_MODEL_NAME,
        choices=[
            ChatChoice(
                index=0,
                message=ChatMessage(role="assistant", content=answer),
            )
        ],
        usage=usage,
    )


def estimate_usage(messages: list[Message], answer: str) -> Usage:
    prompt_tokens = sum(estimate_tokens(message.get("content", "")) for message in messages)
    completion_tokens = estimate_tokens(answer)
    return Usage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


def main() -> None:
    uvicorn.run(
        "src.proxy_server:app",
        host=config.PROXY_HOST,
        port=config.PROXY_PORT,
    )


if __name__ == "__main__":
    main()
