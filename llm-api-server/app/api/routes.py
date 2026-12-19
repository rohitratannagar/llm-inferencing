"""HTTP routes exposed by the FastAPI backend."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.schemas.chat import (
    ChatCompletionsRequest,
    ChatCompletionsResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
)
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)
router = APIRouter()


def _llm(request: Request) -> LLMService:
    return request.app.state.llm_service


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return backend liveness information."""
    settings = get_settings()
    return HealthResponse(status="ok", vllm_base_url=settings.vllm_base_url)


@router.get("/models")
async def list_models(request: Request) -> dict[str, Any]:
    """Fetch available models from vLLM."""
    return await _llm(request).list_models()


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    """Single-turn chat: validate, forward to vLLM, return the assistant answer."""
    service = _llm(request)
    completion = await service.chat_completion(
        [{"role": "user", "content": payload.message}],
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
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
        max_tokens=payload.max_tokens,
    )
    answer = service.extract_answer(completion)
    logger.info("Chat completions finished with %d history messages", len(messages))
    return ChatCompletionsResponse(
        answer=answer,
        model=completion.get("model", settings.vllm_model),
        usage=completion.get("usage"),
    )
