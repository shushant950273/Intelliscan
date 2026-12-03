"""Abstract LLM provider interface, response wrapper, and hashing helpers."""

import hashlib
import json
from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T", bound=BaseModel)


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider fails to produce a valid structured response."""

    def __init__(
        self,
        message: str,
        *,
        is_transient: bool = False,
        status_code: int | None = None,
    ) -> None:
        """Initialize the provider error with retry classification metadata."""
        super().__init__(message)
        self.is_transient = is_transient
        self.status_code = status_code


class LLMResponse(BaseModel, Generic[T]):
    """Typed wrapper returned by every LLMProvider call."""

    model_config = ConfigDict(frozen=True)

    data: T
    model_id_used: str
    is_fallback_model: bool = False
    cached: bool = False
    prompt_hash: str


def compute_prompt_hash(
    prompt: str,
    system_prompt: str | None = None,
    prompt_version: str = "v1",
) -> str:
    """Compute a deterministic SHA-256 hex digest for a prompt invocation."""
    payload = json.dumps(
        {
            "prompt_version": prompt_version,
            "system_prompt": system_prompt or "",
            "prompt": prompt,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_cache_key(
    model_id: str,
    prompt_version: str,
    system_prompt: str | None,
    prompt: str,
    schema_name: str,
) -> str:
    """Compute a deterministic SHA-256 cache key for an LLM structured request."""
    payload = json.dumps(
        {
            "model_id": model_id,
            "prompt_version": prompt_version,
            "system_prompt": system_prompt or "",
            "prompt": prompt,
            "schema": schema_name,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LLMProvider(ABC):
    """Abstract base class for swappable structured-output LLM providers."""

    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        response_schema: type[T],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[T]:
        """Generate a response strictly validated against ``response_schema``."""

    @abstractmethod
    def get_model_id(self) -> str:
        """Return the configured primary model identifier string."""
