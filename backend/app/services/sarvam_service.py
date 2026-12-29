"""
Sarvam AI Service Layer (Modular voice + LLM provider).

Verified against official docs (docs.sarvam.ai):
- STT: POST https://api.sarvam.ai/speech-to-text
       Model: saaras:v4 (supports mode=transcribe|codemix|translate|translit|verbatim)
       Header: api-subscription-key
- LLM: POST https://api.sarvam.ai/v1/chat/completions (OpenAI-compatible)
       Model: sarvam-105b-conversations (sarvam-m is deprecated)
       Supports tools & tool_choice
- TTS: POST https://api.sarvam.ai/text-to-speech
       Model: bulbul:v3 (or bulbul:v4-flash)
       Speakers (v3): shubh, ratan, neha, priya (te-IN & en-IN supported)
       Returns base64-encoded WAV in `audios` array
"""

from __future__ import annotations

import logging
from typing import Any
import httpx

from app.config import get_settings
from app.utils.helpers import language_to_bcp47

logger = logging.getLogger("officeops.sarvam")


class SarvamServiceError(Exception):
    """Raised when a live Sarvam API call fails."""


class SarvamService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live(self) -> bool:
        return self.settings.is_sarvam_configured

    @property
    def provider_mode(self) -> str:
        return "sarvam_live" if self.is_live else "dev_fallback"

    def _headers(self, json_content: bool = True) -> dict[str, str]:
        headers = {
            "api-subscription-key": self.settings.sarvam_api_key,
        }
        if json_content:
            headers["Content-Type"] = "application/json"
        return headers

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        language_code: str | None = None,
        mode: str = "codemix",
    ) -> dict[str, Any]:
        """Transcribe audio using Sarvam Saaras v4 STT."""
        if not audio_bytes:
            raise SarvamServiceError("Audio payload is empty.")

        if not self.is_live:
            return {
                "ok": False,
                "provider_mode": "dev_fallback",
                "error": "SARVAM_API_KEY is not configured. Using browser speech recognition or text fallback.",
                "transcript": "",
                "language_code": language_code or "en-IN",
            }

        url = f"{self.settings.sarvam_base_url.rstrip('/')}/speech-to-text"
        form_data: dict[str, str] = {
            "model": self.settings.sarvam_stt_model,
            "mode": mode if mode in ("transcribe", "translate", "verbatim", "translit", "codemix") else "codemix",
        }
        if language_code and language_code in ("en-IN", "te-IN", "hi-IN", "unknown"):
            form_data["language_code"] = language_code
        elif language_code == "tenglish":
            form_data["language_code"] = "te-IN"
            form_data["mode"] = "codemix"

        files = {
            "file": (filename or "recording.webm", audio_bytes, content_type or "audio/webm"),
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=self._headers(json_content=False), data=form_data, files=files)
            if resp.status_code >= 400:
                logger.error("Sarvam STT error %s: %s", resp.status_code, resp.text[:400])
                raise SarvamServiceError(f"Sarvam STT failed ({resp.status_code}): {resp.text[:200]}")
            data = resp.json()
            return {
                "ok": True,
                "provider_mode": "sarvam_live",
                "model": self.settings.sarvam_stt_model,
                "transcript": (data.get("transcript") or "").strip(),
                "language_code": data.get("language_code") or language_code or "en-IN",
                "raw": data,
            }
        except httpx.RequestError as exc:
            logger.exception("Sarvam STT network error")
            raise SarvamServiceError(f"Unable to reach Sarvam STT: {exc}") from exc

    async def chat_completion(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] = "auto",
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> dict[str, Any]:
        """Call Sarvam OpenAI-compatible Chat Completions endpoint."""
        if not self.is_live:
            raise SarvamServiceError("SARVAM_API_KEY is not configured.")

        endpoint = self.settings.sarvam_llm_endpoint
        if not endpoint.startswith("/"):
            endpoint = "/" + endpoint
        url = f"{self.settings.sarvam_base_url.rstrip('/')}{endpoint}"

        payload: dict[str, Any] = {
            "model": self.settings.sarvam_llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        headers = {
            **self._headers(json_content=True),
            "Authorization": f"Bearer {self.settings.sarvam_api_key}",
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                logger.error("Sarvam LLM error %s: %s", resp.status_code, resp.text[:500])
                raise SarvamServiceError(f"Sarvam LLM failed ({resp.status_code}): {resp.text[:250]}")
            return resp.json()
        except httpx.RequestError as exc:
            logger.exception("Sarvam LLM network error")
            raise SarvamServiceError(f"Unable to reach Sarvam LLM: {exc}") from exc

    async def synthesize_speech(
        self,
        text: str,
        language_code: str = "en-IN",
        speaker: str | None = None,
        pace: float = 1.0,
    ) -> dict[str, Any]:
        """Synthesize natural voice using Sarvam Bulbul TTS."""
        clean_text = (text or "").strip()
        if not clean_text:
            raise SarvamServiceError("Text for speech synthesis is empty.")

        # Truncate to documented REST sync limit (2500 chars)
        clean_text = clean_text[:2400]
        target_lang = language_to_bcp47(language_code)

        if not self.is_live:
            return {
                "ok": False,
                "provider_mode": "dev_fallback",
                "error": "SARVAM_API_KEY is not configured. Use browser speech synthesis fallback.",
                "audio_base64": None,
                "content_type": "audio/wav",
                "language_code": target_lang,
            }

        url = f"{self.settings.sarvam_base_url.rstrip('/')}/text-to-speech"
        chosen_speaker = speaker or (
            self.settings.sarvam_tts_speaker_te if target_lang == "te-IN" else self.settings.sarvam_tts_speaker_en
        )

        payload: dict[str, Any] = {
            "text": clean_text,
            "target_language_code": target_lang,
            "speaker": chosen_speaker,
            "model": self.settings.sarvam_tts_model,
            "pace": pace,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=self._headers(json_content=True), json=payload)
            if resp.status_code >= 400:
                logger.error("Sarvam TTS error %s: %s", resp.status_code, resp.text[:400])
                raise SarvamServiceError(f"Sarvam TTS failed ({resp.status_code}): {resp.text[:200]}")
            data = resp.json()
            audios = data.get("audios") or []
            audio_b64 = "".join(audios) if isinstance(audios, list) else ""
            if not audio_b64:
                raise SarvamServiceError("Sarvam TTS returned empty audio.")
            return {
                "ok": True,
                "provider_mode": "sarvam_live",
                "model": self.settings.sarvam_tts_model,
                "speaker": chosen_speaker,
                "language_code": target_lang,
                "audio_base64": audio_b64,
                "content_type": "audio/wav",
            }
        except httpx.RequestError as exc:
            logger.exception("Sarvam TTS network error")
            raise SarvamServiceError(f"Unable to reach Sarvam TTS: {exc}") from exc


sarvam_service = SarvamService()
