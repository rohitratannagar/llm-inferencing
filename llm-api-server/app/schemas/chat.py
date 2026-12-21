"""Pydantic request and response models for chat endpoints."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Simple single-turn chat request."""

    message: str = Field(..., min_length=1, description="User message to send to the model")
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    # None → API uses Settings.max_model_len (from ConfigMap / env).
    max_tokens: int | None = Field(
        None,
        ge=1,
        description="Max completion tokens; defaults to configured max_model_len",
    )


class ChatResponse(BaseModel):
    """Clean assistant reply for simple chat."""

    answer: str


class ChatMessage(BaseModel):
    """One message in a multi-turn conversation."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatCompletionsRequest(BaseModel):
    """Multi-turn chat request that preserves conversation history."""

    messages: list[ChatMessage] = Field(..., min_length=1)
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    max_tokens: int | None = Field(
        None,
        ge=1,
        description="Max completion tokens; defaults to configured max_model_len",
    )


class ChatCompletionsResponse(BaseModel):
    """Assistant reply plus echoed conversation context."""

    answer: str
    model: str
    usage: dict[str, Any] | None = None


class HealthResponse(BaseModel):
    """Backend health payload."""

    status: str
    vllm_base_url: str


class RuntimeConfigResponse(BaseModel):
    """Public runtime knobs for clients (UI, scripts)."""

    model: str
    max_model_len: int
    vllm_base_url: str
