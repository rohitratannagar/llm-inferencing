"""HTTP routes exposed by the FastAPI backend."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.schemas.chat import (
    ChatCompletionsRequest,
    ChatCompletionsResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    RuntimeConfigResponse,
)
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)
router = APIRouter()


def _llm(request: Request) -> LLMService:
    return request.app.state.llm_service


def _resolve_max_tokens(requested: int | None, settings: Settings) -> int:
    """Default to configured context window; reject values above it."""
    max_tokens = settings.max_model_len if requested is None else requested
    if max_tokens > settings.max_model_len:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"max_tokens ({max_tokens}) exceeds configured max_model_len "
                f"({settings.max_model_len})"
            ),
        )
    return max_tokens


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return backend liveness information."""
    settings = get_settings()
    return HealthResponse(status="ok", vllm_base_url=settings.vllm_base_url)


@router.get("/config", response_model=RuntimeConfigResponse)
async def runtime_config() -> RuntimeConfigResponse:
    """Expose model + context window for UIs and clients."""
    settings = get_settings()
    return RuntimeConfigResponse(
        model=settings.vllm_model,
        max_model_len=settings.max_model_len,
        vllm_base_url=settings.vllm_base_url,
    )


@router.get("/models")
async def list_models(request: Request) -> dict[str, Any]:
    """Fetch available models from vLLM."""
    return await _llm(request).list_models()


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    """Single-turn chat: validate, forward to vLLM, return the assistant answer."""
    settings = get_settings()
    service = _llm(request)
    completion = await service.chat_completion(
        [{"role": "user", "content": payload.message}],
        temperature=payload.temperature,
        max_tokens=_resolve_max_tokens(payload.max_tokens, settings),
    )
    answer = service.extract_answer(completion)
    logger.info("Chat completed (%d chars)", len(answer))
    return ChatResponse(answer=answer)


@router.post("/chat/completions", response_model=ChatCompletionsResponse)
async def chat_completions(
    payload: ChatCompletionsRequest,
    request: Request,
) -> ChatCompletionsResponse:
    """Multi-turn chat that forwards full message history to vLLM."""
    settings = get_settings()
    service = _llm(request)
    messages = [message.model_dump() for message in payload.messages]
    completion = await service.chat_completion(
        messages,
        temperature=payload.temperature,
        max_tokens=_resolve_max_tokens(payload.max_tokens, settings),
    )
    answer = service.extract_answer(completion)
    logger.info("Chat completions finished with %d history messages", len(messages))
    return ChatCompletionsResponse(
        answer=answer,
        model=completion.get("model", settings.vllm_model),
        usage=completion.get("usage"),
    )
