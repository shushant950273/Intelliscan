"""On-disk JSON response cache wrapper for LLMProvider implementations."""

import json
from pathlib import Path

from pydantic import ValidationError

from intelliscan.core.llm.base import (
    LLMProvider,
    LLMResponse,
    T,
    compute_cache_key,
    compute_prompt_hash,
)

DEFAULT_CACHE_DIR = Path(".cache") / "llm"


class CachedLLMProvider(LLMProvider):
    """Decorator that caches validated LLM responses on disk using SHA-256 keys.

    Failures and exceptions from the inner provider are strictly never cached.
    """

    def __init__(
        self,
        inner: LLMProvider,
        cache_dir: Path | str = DEFAULT_CACHE_DIR,
    ) -> None:
        """Initialize the disk cache around an inner ``LLMProvider``."""
        self.inner = inner
        self.cache_dir = Path(cache_dir)

    def get_model_id(self) -> str:
        """Return the wrapped provider's model identifier."""
        return self.inner.get_model_id()

    def _cache_file_path(
        self,
        prompt: str,
        response_schema: type[T],
        system_prompt: str | None,
        prompt_version: str,
    ) -> Path:
        key = compute_cache_key(
            model_id=self.get_model_id(),
            prompt_version=prompt_version,
            system_prompt=system_prompt,
            prompt=prompt,
            schema_name=response_schema.__name__,
        )
        return self.cache_dir / f"{key}.json"

    def _read_cached_response(
        self,
        cache_path: Path,
        response_schema: type[T],
        expected_prompt_hash: str,
    ) -> LLMResponse[T] | None:
        """Read and validate a cached entry, returning None if missing or corrupt."""
        if not cache_path.is_file():
            return None

        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            validated_data = response_schema.model_validate(payload["data"])
            return LLMResponse[T](
                data=validated_data,
                model_id_used=str(payload["model_id_used"]),
                is_fallback_model=bool(payload.get("is_fallback_model", False)),
                cached=True,
                prompt_hash=str(payload.get("prompt_hash") or expected_prompt_hash),
            )
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValidationError):
            return None

    def _write_cached_response(
        self,
        cache_path: Path,
        response: LLMResponse[T],
    ) -> None:
        """Persist a validated response to disk."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "model_id_used": response.model_id_used,
            "is_fallback_model": response.is_fallback_model,
            "prompt_hash": response.prompt_hash,
            "data": response.data.model_dump(mode="json"),
        }
        cache_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[T],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[T]:
        """Return a cached response on hit, or call inner provider and cache valid output."""
        prompt_hash = compute_prompt_hash(
            prompt,
            system_prompt=system_prompt,
            prompt_version=prompt_version,
        )
        cache_path = self._cache_file_path(
            prompt=prompt,
            response_schema=response_schema,
            system_prompt=system_prompt,
            prompt_version=prompt_version,
        )

        cached_response = self._read_cached_response(
            cache_path,
            response_schema=response_schema,
            expected_prompt_hash=prompt_hash,
        )
        if cached_response is not None:
            return cached_response

        # Never swallow or cache exceptions from the inner provider.
        response = self.inner.generate_structured(
            prompt,
            response_schema,
            system_prompt=system_prompt,
            prompt_version=prompt_version,
        )
        self._write_cached_response(cache_path, response)
        return response
