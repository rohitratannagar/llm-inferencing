"""Async client wrapper around the OpenAI-compatible vLLM API."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings

logger = logging.getLogger(__name__)


class LLMService:
    """Talks to vLLM over HTTPX using a shared client lifecycle."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._client = client
        self._base_url = settings.vllm_base_url.rstrip("/")

    async def list_models(self) -> dict[str, Any]:
        """Proxy GET /v1/models from vLLM."""
        return await self._request("GET", "/v1/models")

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Call vLLM POST /v1/chat/completions and return the raw JSON body."""
        payload = {
            "model": self._settings.vllm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        return await self._request("POST", "/v1/chat/completions", json=payload)

    @staticmethod
    def extract_answer(completion: dict[str, Any]) -> str:
        """Pull the assistant text out of an OpenAI-style completion response."""
        try:
            content = completion["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            logger.error("Unexpected vLLM completion shape: %s", completion)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="vLLM returned an unexpected response format",
            ) from exc

        if content is None:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="vLLM returned an empty assistant message",
            )
        return content

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        logger.info("%s %s", method, url)
        try:
            response = await self._client.request(method, url, json=json)
        except httpx.TimeoutException as exc:
            logger.exception("Timed out talking to vLLM at %s", url)
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Timed out waiting for vLLM",
            ) from exc
        except httpx.RequestError as exc:
            logger.exception("Failed to reach vLLM at %s", url)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Unable to reach vLLM: {exc}",
            ) from exc

        if response.status_code >= 400:
            logger.error(
                "vLLM error %s for %s: %s",
                response.status_code,
                url,
                response.text,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={
                    "message": "vLLM request failed",
                    "upstream_status": response.status_code,
                    "upstream_body": _safe_json_or_text(response),
                },
            )

        return response.json()


def _safe_json_or_text(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return response.text
