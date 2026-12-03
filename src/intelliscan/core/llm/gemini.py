"""Google Gemini implementation of the LLMProvider interface."""

import os
from typing import Any

from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from intelliscan.core.llm.base import (
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    T,
    compute_prompt_hash,
)

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
_TRANSIENT_STATUS_CODES = frozenset({408, 429, 502, 503, 504})


class GeminiLLMProvider(LLMProvider):
    """LLMProvider adapter backed by the official ``google-genai`` SDK."""

    def __init__(
        self,
        model_id: str | None = None,
        api_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        """Initialize the Gemini provider from explicit args or environment variables.

        Args:
            model_id: Gemini model name; defaults to ``GEMINI_MODEL`` env var or
                ``gemini-2.5-flash``.
            api_key: API key; defaults to ``GEMINI_API_KEY`` env var.
            client: Optional pre-built ``genai.Client`` (primarily for testing).
        """
        resolved_model = (
            model_id or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        ).strip()
        if not resolved_model or resolved_model == "your_model_name_here":
            resolved_model = DEFAULT_GEMINI_MODEL
        self._model_id = resolved_model

        if client is not None:
            self._client = client
            return

        resolved_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        if not resolved_key or resolved_key == "your_key_here":
            raise LLMProviderError(
                "GEMINI_API_KEY is missing or unconfigured in environment.",
                is_transient=False,
            )
        self._client = genai.Client(api_key=resolved_key)

    def get_model_id(self) -> str:
        """Return the configured Gemini model identifier."""
        return self._model_id

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[T],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[T]:
        """Call Gemini in structured JSON mode and validate output against ``response_schema``."""
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            system_instruction=system_prompt,
        )

        try:
            response = self._client.models.generate_content(
                model=self._model_id,
                contents=prompt,
                config=config,
            )
        except errors.APIError as exc:
            status_code = getattr(exc, "code", None)
            is_transient = status_code in _TRANSIENT_STATUS_CODES
            raise LLMProviderError(
                f"Gemini API error ({status_code}): {exc}",
                is_transient=is_transient,
                status_code=status_code,
            ) from exc
        except (TimeoutError, ConnectionError, OSError) as exc:
            raise LLMProviderError(
                f"Transient network error calling Gemini: {exc}",
                is_transient=True,
            ) from exc

        parsed = self._parse_response(response, response_schema)
        prompt_hash = compute_prompt_hash(
            prompt,
            system_prompt=system_prompt,
            prompt_version=prompt_version,
        )
        return LLMResponse[T](
            data=parsed,
            model_id_used=self._model_id,
            is_fallback_model=False,
            cached=False,
            prompt_hash=prompt_hash,
        )

    @staticmethod
    def _parse_response(response: Any, response_schema: type[T]) -> T:
        """Validate the SDK response against ``response_schema``."""
        parsed_attr = getattr(response, "parsed", None)
        if isinstance(parsed_attr, response_schema):
            return parsed_attr
        if parsed_attr is not None:
            try:
                return response_schema.model_validate(parsed_attr)
            except ValidationError as exc:
                raise LLMProviderError(
                    f"Gemini parsed payload failed schema validation: {exc}",
                    is_transient=False,
                ) from exc

        raw_text = getattr(response, "text", None)
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise LLMProviderError(
                "Gemini returned an empty response body.",
                is_transient=False,
            )

        try:
            return response_schema.model_validate_json(raw_text)
        except ValidationError as exc:
            raise LLMProviderError(
                f"Gemini JSON output failed schema validation: {exc}",
                is_transient=False,
            ) from exc
