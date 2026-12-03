"""Offline unit tests for LLMProvider, Gemini adapter, retry, and disk cache."""

from pathlib import Path
from typing import Any

import pytest
from google.genai import errors
from pydantic import BaseModel, Field

from intelliscan.core.llm import (
    DEFAULT_GEMINI_MODEL,
    CachedLLMProvider,
    GeminiLLMProvider,
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    RetryingLLMProvider,
    compute_cache_key,
    compute_prompt_hash,
)


class _DummyVerdict(BaseModel):
    verdict: str
    confidence: float = Field(ge=0.0, le=1.0)


class _FakeProvider(LLMProvider):
    """Programmable offline fake provider for unit tests."""

    def __init__(
        self,
        model_id: str = "fake-primary",
        outcomes: list[BaseModel | Exception] | None = None,
    ) -> None:
        self.model_id = model_id
        self.outcomes = list(outcomes or [])
        self.calls = 0

    def get_model_id(self) -> str:
        return self.model_id

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[Any],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[Any]:
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else _DummyVerdict(verdict="TP", confidence=0.9)
        if isinstance(outcome, Exception):
            raise outcome

        validated = response_schema.model_validate(outcome.model_dump())
        return LLMResponse(
            data=validated,
            model_id_used=self.model_id,
            is_fallback_model=False,
            cached=False,
            prompt_hash=compute_prompt_hash(
                prompt,
                system_prompt=system_prompt,
                prompt_version=prompt_version,
            ),
        )


def test_hash_and_cache_key_determinism_and_sensitivity() -> None:
    """Prompt hash and cache key are stable and change when any key input changes."""
    h1 = compute_prompt_hash("analyze x", system_prompt="sys", prompt_version="v1")
    h2 = compute_prompt_hash("analyze x", system_prompt="sys", prompt_version="v1")
    h3 = compute_prompt_hash("analyze x", system_prompt="sys", prompt_version="v2")
    assert h1 == h2
    assert h1 != h3

    k1 = compute_cache_key("m1", "v1", "sys", "p", "_DummyVerdict")
    k_model = compute_cache_key("m2", "v1", "sys", "p", "_DummyVerdict")
    k_ver = compute_cache_key("m1", "v2", "sys", "p", "_DummyVerdict")
    assert len({k1, k_model, k_ver}) == 3


def test_cached_provider_hit_miss_and_key_invalidation(tmp_path: Path) -> None:
    """CachedLLMProvider hits disk on repeat requests and misses on version/prompt change."""
    inner = _FakeProvider(
        model_id="gemini-2.5-flash",
        outcomes=[
            _DummyVerdict(verdict="TRUE_POSITIVE", confidence=0.95),
            _DummyVerdict(verdict="FALSE_POSITIVE", confidence=0.88),
        ],
    )
    cached = CachedLLMProvider(inner, cache_dir=tmp_path / "llm_cache")

    # 1. Miss -> calls inner, writes cache
    r1 = cached.generate_structured("code A", _DummyVerdict, system_prompt="sys", prompt_version="v1")
    assert r1.cached is False
    assert r1.data.verdict == "TRUE_POSITIVE"
    assert inner.calls == 1

    # 2. Hit -> does NOT call inner, preserves prompt_hash
    r2 = cached.generate_structured("code A", _DummyVerdict, system_prompt="sys", prompt_version="v1")
    assert r2.cached is True
    assert r2.data.verdict == "TRUE_POSITIVE"
    assert r2.prompt_hash == r1.prompt_hash
    assert inner.calls == 1

    # 3. Invalidation on prompt_version change -> calls inner again
    r3 = cached.generate_structured("code A", _DummyVerdict, system_prompt="sys", prompt_version="v2")
    assert r3.cached is False
    assert r3.data.verdict == "FALSE_POSITIVE"
    assert inner.calls == 2


def test_cached_provider_never_caches_errors(tmp_path: Path) -> None:
    """Failures must never be written to the disk cache."""
    cache_dir = tmp_path / "llm_cache"
    inner = _FakeProvider(
        outcomes=[
            LLMProviderError("503 overload", is_transient=True, status_code=503),
            _DummyVerdict(verdict="UNCERTAIN", confidence=0.5),
        ]
    )
    cached = CachedLLMProvider(inner, cache_dir=cache_dir)

    with pytest.raises(LLMProviderError, match="503 overload"):
        cached.generate_structured("code B", _DummyVerdict)

    assert not list(cache_dir.glob("*.json")) if cache_dir.exists() else True

    recovered = cached.generate_structured("code B", _DummyVerdict)
    assert recovered.cached is False
    assert recovered.data.verdict == "UNCERTAIN"
    assert inner.calls == 2


def test_cached_provider_recovers_from_corrupt_cache_file(tmp_path: Path) -> None:
    """Corrupt cache JSON does not crash and falls back to inner provider."""
    cache_dir = tmp_path / "llm_cache"
    cache_dir.mkdir(parents=True)
    key = compute_cache_key("fake-primary", "v1", None, "code C", "_DummyVerdict")
    (cache_dir / f"{key}.json").write_text("{corrupt", encoding="utf-8")

    inner = _FakeProvider(outcomes=[_DummyVerdict(verdict="TRUE_POSITIVE", confidence=0.9)])
    cached = CachedLLMProvider(inner, cache_dir=cache_dir)

    resp = cached.generate_structured("code C", _DummyVerdict)
    assert resp.cached is False
    assert resp.data.verdict == "TRUE_POSITIVE"
    assert inner.calls == 1


def test_retrying_provider_retries_transient_errors_then_succeeds() -> None:
    """RetryingLLMProvider retries transient errors (429/503) up to max_attempts."""
    primary = _FakeProvider(
        outcomes=[
            LLMProviderError("rate limit", is_transient=True, status_code=429),
            LLMProviderError("unavailable", is_transient=True, status_code=503),
            _DummyVerdict(verdict="FALSE_POSITIVE", confidence=0.92),
        ]
    )
    retrying = RetryingLLMProvider(
        primary,
        max_attempts=3,
        initial_wait_seconds=0.0,
        max_wait_seconds=0.0,
        jitter_seconds=0.0,
    )

    resp = retrying.generate_structured("prompt", _DummyVerdict)
    assert primary.calls == 3
    assert resp.is_fallback_model is False
    assert resp.data.verdict == "FALSE_POSITIVE"


def test_retrying_provider_fails_immediately_on_non_transient_error() -> None:
    """Non-transient errors (e.g. 401 invalid API key) do not retry or invoke fallback."""
    primary = _FakeProvider(
        outcomes=[LLMProviderError("invalid api key", is_transient=False, status_code=401)]
    )
    fallback = _FakeProvider(model_id="fake-fallback")
    retrying = RetryingLLMProvider(
        primary,
        fallback=fallback,
        max_attempts=3,
        initial_wait_seconds=0.0,
        max_wait_seconds=0.0,
        jitter_seconds=0.0,
    )

    with pytest.raises(LLMProviderError, match="invalid api key"):
        retrying.generate_structured("prompt", _DummyVerdict)

    assert primary.calls == 1
    assert fallback.calls == 0


def test_retrying_provider_switches_to_fallback_after_exhaustion() -> None:
    """When primary transient retries exhaust, fallback provider is used and flagged."""
    primary = _FakeProvider(
        model_id="gemini-2.5-flash",
        outcomes=[
            LLMProviderError("429", is_transient=True, status_code=429),
            LLMProviderError("429", is_transient=True, status_code=429),
        ],
    )
    fallback = _FakeProvider(
        model_id="gemini-2.5-flash-lite",
        outcomes=[_DummyVerdict(verdict="TRUE_POSITIVE", confidence=0.85)],
    )
    retrying = RetryingLLMProvider(
        primary,
        fallback=fallback,
        max_attempts=2,
        initial_wait_seconds=0.0,
        max_wait_seconds=0.0,
        jitter_seconds=0.0,
    )

    resp = retrying.generate_structured("prompt", _DummyVerdict)
    assert primary.calls == 2
    assert fallback.calls == 1
    assert resp.model_id_used == "gemini-2.5-flash-lite"
    assert resp.is_fallback_model is True
    assert resp.data.verdict == "TRUE_POSITIVE"


def test_gemini_provider_requires_api_key_and_parses_mock_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GeminiLLMProvider checks env API key and maps SDK responses/errors cleanly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    with pytest.raises(LLMProviderError, match="GEMINI_API_KEY is missing"):
        GeminiLLMProvider()

    class _FakeModels:
        def __init__(self, result: Any) -> None:
            self._result = result

        def generate_content(self, **kwargs: Any) -> Any:
            if isinstance(self._result, Exception):
                raise self._result
            return self._result

    class _FakeClient:
        def __init__(self, result: Any) -> None:
            self.models = _FakeModels(result)

    class _FakeResponse:
        def __init__(self, text: str) -> None:
            self.parsed = None
            self.text = text

    ok_provider = GeminiLLMProvider(
        client=_FakeClient(_FakeResponse('{"verdict": "TRUE_POSITIVE", "confidence": 0.91}'))
    )
    assert ok_provider.get_model_id() == DEFAULT_GEMINI_MODEL
    ok_resp = ok_provider.generate_structured("check", _DummyVerdict)
    assert ok_resp.data.verdict == "TRUE_POSITIVE"
    assert ok_resp.model_id_used == DEFAULT_GEMINI_MODEL

    # 429 APIError -> is_transient=True
    err_429 = errors.APIError(429, {"error": {"message": "quota"}})
    transient_provider = GeminiLLMProvider(client=_FakeClient(err_429))
    with pytest.raises(LLMProviderError) as exc_429:
        transient_provider.generate_structured("check", _DummyVerdict)
    assert exc_429.value.is_transient is True
    assert exc_429.value.status_code == 429

    # 401 APIError -> is_transient=False
    err_401 = errors.APIError(401, {"error": {"message": "bad key"}})
    auth_provider = GeminiLLMProvider(client=_FakeClient(err_401))
    with pytest.raises(LLMProviderError) as exc_401:
        auth_provider.generate_structured("check", _DummyVerdict)
    assert exc_401.value.is_transient is False
    assert exc_401.value.status_code == 401

    # Invalid JSON -> non-transient LLMProviderError
    bad_json_provider = GeminiLLMProvider(client=_FakeClient(_FakeResponse("{bad json")))
    with pytest.raises(LLMProviderError) as exc_bad:
        bad_json_provider.generate_structured("check", _DummyVerdict)
    assert exc_bad.value.is_transient is False
