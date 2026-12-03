"""Retry with exponential backoff and optional fallback model wrapper."""

from tenacity import (
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from intelliscan.core.llm.base import (
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    T,
)


def _is_transient_error(exc: BaseException) -> bool:
    """Return True only for transient LLMProviderError failures (e.g. 429/503/timeout)."""
    return isinstance(exc, LLMProviderError) and exc.is_transient


class RetryingLLMProvider(LLMProvider):
    """Decorator adding bounded exponential backoff + jitter and fallback model support."""

    def __init__(
        self,
        primary: LLMProvider,
        fallback: LLMProvider | None = None,
        *,
        max_attempts: int = 3,
        initial_wait_seconds: float = 1.0,
        max_wait_seconds: float = 8.0,
        jitter_seconds: float = 0.5,
    ) -> None:
        """Initialize the retrying wrapper around a primary (and optional fallback) provider."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        self.primary = primary
        self.fallback = fallback
        self.max_attempts = max_attempts
        self.initial_wait_seconds = initial_wait_seconds
        self.max_wait_seconds = max_wait_seconds
        self.jitter_seconds = jitter_seconds

    def get_model_id(self) -> str:
        """Return the primary provider's configured model identifier."""
        return self.primary.get_model_id()

    def _call_with_retry(
        self,
        provider: LLMProvider,
        prompt: str,
        response_schema: type[T],
        *,
        system_prompt: str | None,
        prompt_version: str,
    ) -> LLMResponse[T]:
        """Invoke ``provider`` with bounded exponential backoff on transient errors."""
        retrying = Retrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=wait_exponential_jitter(
                initial=self.initial_wait_seconds,
                max=self.max_wait_seconds,
                jitter=self.jitter_seconds,
            ),
            retry=retry_if_exception(_is_transient_error),
            reraise=True,
        )
        for attempt in retrying:
            with attempt:
                return provider.generate_structured(
                    prompt,
                    response_schema,
                    system_prompt=system_prompt,
                    prompt_version=prompt_version,
                )
        raise LLMProviderError("Retry loop exited unexpectedly.")  # pragma: no cover

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[T],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[T]:
        """Execute primary provider with retries, falling back on transient exhaustion."""
        try:
            return self._call_with_retry(
                self.primary,
                prompt,
                response_schema,
                system_prompt=system_prompt,
                prompt_version=prompt_version,
            )
        except LLMProviderError as primary_exc:
            if not primary_exc.is_transient or self.fallback is None:
                raise

            fallback_resp = self._call_with_retry(
                self.fallback,
                prompt,
                response_schema,
                system_prompt=system_prompt,
                prompt_version=prompt_version,
            )
            return fallback_resp.model_copy(update={"is_fallback_model": True})
