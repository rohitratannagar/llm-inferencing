"""FastAPI application entrypoint with shared HTTPX client lifecycle."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

import httpx
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.services.llm_service import LLMService

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create one HTTPX client for the process lifetime and wire LLMService."""
    timeout = httpx.Timeout(settings.vllm_timeout, connect=10.0)
    client = httpx.AsyncClient(timeout=timeout)
    app.state.http_client = client
    app.state.llm_service = LLMService(settings, client)
    logger.info(
        "Started LLM API server; vLLM base URL=%s model=%s max_model_len=%s",
        settings.vllm_base_url,
        settings.vllm_model,
        settings.max_model_len,
    )
    try:
        yield
    finally:
        await client.aclose()
        logger.info("HTTPX client closed")


app = FastAPI(
    title="LLM API Server",
    description="FastAPI backend that proxies chat requests to a vLLM OpenAI-compatible server.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


def run() -> None:
    """Run Uvicorn using host/port from environment configuration."""
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


if __name__ == "__main__":
    run()
