from __future__ import annotations

from typing import Any, List, Optional, Sequence

import httpx
from google import genai
from google.genai import errors, types

from app.core.config import get_settings


class GeminiServiceError(Exception):
    """Structured exception raised when Gemini API cannot complete a request."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class GeminiClientWrapper:
    """Configurable wrapper around the official google-genai SDK."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self._explicit_key = api_key
        self._explicit_model = model

    def _get_config(self) -> tuple[str, List[str]]:
        settings = get_settings()
        key = (self._explicit_key if self._explicit_key is not None else settings.resolved_gemini_api_key()).strip()
        primary = (self._explicit_model or settings.gemini_model).strip() or "gemini-2.5-flash-lite"
        if not key:
            raise GeminiServiceError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in your .env file to enable AI responses.",
                status_code=503,
            )

        candidates = [primary]
        if self._explicit_model is None:
            for fb in settings.gemini_fallback_model_list:
                if fb not in candidates:
                    candidates.append(fb)
        return key, candidates

    def _build_client(self, api_key: str) -> genai.Client:
        return genai.Client(api_key=api_key)

    @staticmethod
    def _is_retryable_with_fallback(exc: Exception) -> bool:
        if isinstance(exc, errors.APIError):
            code = getattr(exc, "code", None)
            msg = str(exc).lower()
            return code in (429, 503, 504) or any(
                token in msg for token in ("quota", "rate limit", "resource_exhausted", "unavailable", "deadline")
            )
        return isinstance(exc, (httpx.TimeoutException, TimeoutError))

    def _translate_api_error(self, exc: Exception, model: str) -> GeminiServiceError:
        if isinstance(exc, GeminiServiceError):
            return exc

        if isinstance(exc, errors.APIError):
            code = getattr(exc, "code", None) or 502
            msg = str(exc)
            lower = msg.lower()
            if code in (401, 403) or "api key" in lower or "permission" in lower or "unauthenticated" in lower:
                return GeminiServiceError(
                    "Invalid or unauthorized Gemini API key. Please check GEMINI_API_KEY in .env.",
                    status_code=401,
                )
            if code == 429 or "quota" in lower or "rate limit" in lower or "resource_exhausted" in lower:
                return GeminiServiceError(
                    "Gemini API quota or rate limit exceeded. Please wait briefly or verify your AI Studio quota.",
                    status_code=429,
                )
            if code == 404 or "not found" in lower or "unsupported" in lower:
                return GeminiServiceError(
                    f"Configured Gemini model '{model}' is unavailable. Update GEMINI_MODEL in .env.",
                    status_code=502,
                )
            return GeminiServiceError(f"Gemini API error ({code}): {msg}", status_code=502)

        if isinstance(exc, (httpx.HTTPError, TimeoutError, ConnectionError, OSError)):
            return GeminiServiceError(
                "Network error while communicating with Gemini API. Verify internet connectivity and retry.",
                status_code=503,
            )

        return GeminiServiceError(f"Unexpected Gemini service error: {exc}", status_code=502)

    def _call_with_fallback(self, contents: Any, config: types.GenerateContentConfig, empty_msg: str) -> str:
        api_key, models = self._get_config()
        client = self._build_client(api_key)

        last_exc: Exception | None = None
        last_model = models[0]

        for idx, model in enumerate(models):
            last_model = model
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
                text = (getattr(response, "text", None) or "").strip()
                if not text:
                    raise GeminiServiceError(empty_msg, status_code=502)
                return text
            except Exception as exc:
                last_exc = exc
                if idx < len(models) - 1 and self._is_retryable_with_fallback(exc):
                    continue
                raise self._translate_api_error(exc, model) from exc

        assert last_exc is not None
        raise self._translate_api_error(last_exc, last_model) from last_exc

    def generate_text(
        self,
        prompt: str,
        *,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2,
        history: Optional[Sequence[dict[str, str]]] = None,
    ) -> str:
        """Generate text from Gemini using optional system prompt and prior turns."""
        contents: List[Any] = []
        if history:
            for turn in history:
                role = "user" if turn.get("role") == "user" else "model"
                text = (turn.get("content") or "").strip()
                if text:
                    contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
        contents.append(prompt)

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
        )
        return self._call_with_fallback(
            contents,
            config,
            "Gemini returned an empty response. Please try again.",
        )

    def analyze_image(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        """Analyze an image using Gemini multimodal understanding."""
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        config = types.GenerateContentConfig(
            temperature=0.25,
            system_instruction=(
                "You are an accurate visual analysis assistant. Inspect the provided image carefully, "
                "answer the user's prompt directly, and format key observations clearly as concise bullet points "
                "when appropriate. Never invent text or objects that are not visible."
            ),
        )
        return self._call_with_fallback(
            [image_part, prompt],
            config,
            "Gemini returned an empty image analysis response.",
        )


def get_gemini_client() -> GeminiClientWrapper:
    return GeminiClientWrapper()
