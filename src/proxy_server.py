import logging
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src import config
from src.aggregator import RSAAggregator
from src.nim_client import Message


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


app = FastAPI(title="RLM RSA Aggregation Proxy")
aggregator = RSAAggregator()
logger = logging.getLogger("proxy_server")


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


@app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
def chat_completions(request: ChatCompletionRequest) -> ChatCompletionResponse:
    if request.stream:
        raise HTTPException(status_code=400, detail="Streaming is not supported.")

    request_id = f"chatcmpl-{uuid.uuid4().hex}"
    logger.info("Proxy request %s received with %s messages.", request_id, len(request.messages))

    try:
        answer = aggregator.aggregate(request.messages)
    except Exception:
        logger.exception("Proxy request %s failed.", request_id)
        raise

    logger.info("Proxy request %s completed.", request_id)
    return build_response(request_id, request.model, request.messages, answer)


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
