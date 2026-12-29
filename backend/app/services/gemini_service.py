"""
Google Gemini Supervisor LLM Service.

Uses Gemini's official OpenAI-compatible REST endpoint:
  POST https://generativelanguage.googleapis.com/v1beta/openai/chat/completions
  Header: Authorization: Bearer <GEMINI_API_KEY>
  Supports standard OpenAI `tools` and `tool_choice` function calling.

This lets Gemini act as the reasoning & tool-orchestration Supervisor Brain
while Sarvam AI handles multilingual Voice/Audio (STT saaras:v4 + TTS bulbul:v3).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
import httpx

from app.config import get_settings

logger = logging.getLogger("officeops.gemini")


class GeminiServiceError(Exception):
    """Raised when a live Gemini API call fails."""


class GeminiService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live(self) -> bool:
        return self.settings.is_gemini_configured

    @property
    def model_name(self) -> str:
        return self.settings.gemini_model

    async def chat_completion(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] = "auto",
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> dict[str, Any]:
        """Call Gemini via its official OpenAI-compatible chat completions endpoint."""
        if not self.is_live:
            raise GeminiServiceError("GEMINI_API_KEY is not configured.")

        url = f"{self.settings.gemini_base_url.rstrip('/')}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.settings.gemini_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        headers = {
            "Authorization": f"Bearer {self.settings.gemini_api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                for attempt in range(2):
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code in (429, 503) and attempt == 0:
                        logger.warning("Gemini returned %s; retrying once after brief backoff.", resp.status_code)
                        await asyncio.sleep(0.8)
                        continue
                    break
            if resp.status_code >= 400:
                logger.error("Gemini API error %s: %s", resp.status_code, resp.text[:500])
                raise GeminiServiceError(f"Gemini Supervisor failed ({resp.status_code}): {resp.text[:250]}")
            return resp.json()
        except httpx.RequestError as exc:
            logger.exception("Gemini network error")
            raise GeminiServiceError(f"Unable to reach Gemini API: {exc}") from exc


gemini_service = GeminiService()
