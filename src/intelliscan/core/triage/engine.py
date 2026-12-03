"""Three-way SAST triage engine with conservative UNCERTAIN safety fallbacks."""

from collections.abc import Sequence

from intelliscan.core.llm.base import (
    LLMProvider,
    LLMProviderError,
    compute_prompt_hash,
)
from intelliscan.core.models import CodeContext, Finding, TriageResult, Verdict
from intelliscan.core.triage.prompts import (
    PROMPT_VERSION,
    TriageDecisionSchema,
    build_triage_prompts,
)


class TriageEngine:
    """Orchestrates prompt construction, LLM triage, and fail-safe UNCERTAIN mapping."""

    def __init__(
        self,
        llm_provider: LLMProvider,
        confidence_threshold: float = 0.70,
        prompt_version: str = PROMPT_VERSION,
    ) -> None:
        """Initialize the triage engine.

        Args:
            llm_provider: Configured ``LLMProvider`` (typically wrapped in retry/cache).
            confidence_threshold: Minimum confidence required for a resolved
                ``TRUE_POSITIVE`` or ``FALSE_POSITIVE`` verdict; lower scores are
                downgraded to ``UNCERTAIN``.
            prompt_version: Prompt template version tag included in cache/prompt hashes.
        """
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0.0 and 1.0.")
        self.llm_provider = llm_provider
        self.confidence_threshold = confidence_threshold
        self.prompt_version = prompt_version

    def triage_finding(self, finding: Finding, context: CodeContext) -> TriageResult:
        """Classify a single finding + code context into a ``TriageResult``."""
        if finding.finding_id != context.finding_id:
            raise ValueError(
                f"Mismatched finding_id: finding={finding.finding_id!r}, "
                f"context={context.finding_id!r}"
            )

        system_prompt, user_prompt = build_triage_prompts(finding, context)
        fallback_prompt_hash = compute_prompt_hash(
            user_prompt,
            system_prompt=system_prompt,
            prompt_version=self.prompt_version,
        )
        configured_model = self.llm_provider.get_model_id()

        if context.parse_error:
            detail = context.error_message or "Source AST parse or file read error."
            return TriageResult(
                finding_id=finding.finding_id,
                verdict=Verdict.UNCERTAIN,
                confidence=0.0,
                explanation=f"Automated triage skipped (parse error): {detail}",
                model_id_used=configured_model,
                is_fallback_model=False,
                prompt_hash=fallback_prompt_hash,
            )

        try:
            response = self.llm_provider.generate_structured(
                user_prompt,
                TriageDecisionSchema,
                system_prompt=system_prompt,
                prompt_version=self.prompt_version,
            )
        except LLMProviderError as exc:
            return TriageResult(
                finding_id=finding.finding_id,
                verdict=Verdict.UNCERTAIN,
                confidence=0.0,
                explanation=f"Automated triage unavailable: API service failure ({exc}).",
                model_id_used=configured_model,
                is_fallback_model=False,
                prompt_hash=fallback_prompt_hash,
            )
        except Exception as exc:  # noqa: BLE001 — fail-safe boundary guarantees no silent crashes
            return TriageResult(
                finding_id=finding.finding_id,
                verdict=Verdict.UNCERTAIN,
                confidence=0.0,
                explanation=f"Automated triage unavailable: unexpected error ({exc}).",
                model_id_used=configured_model,
                is_fallback_model=False,
                prompt_hash=fallback_prompt_hash,
            )

        decision = response.data
        verdict = decision.verdict
        explanation = decision.explanation.strip()

        if (
            verdict in (Verdict.TRUE_POSITIVE, Verdict.FALSE_POSITIVE)
            and decision.confidence < self.confidence_threshold
        ):
            original_verdict = verdict.value
            verdict = Verdict.UNCERTAIN
            explanation = (
                f"{explanation} [Downgraded from {original_verdict} to UNCERTAIN: "
                f"confidence {decision.confidence:.2f} < {self.confidence_threshold:.2f} "
                "threshold.]"
            )

        return TriageResult(
            finding_id=finding.finding_id,
            verdict=verdict,
            confidence=decision.confidence,
            explanation=explanation,
            model_id_used=response.model_id_used,
            is_fallback_model=response.is_fallback_model,
            prompt_hash=response.prompt_hash,
        )

    def triage_all(
        self,
        findings: Sequence[Finding],
        contexts: Sequence[CodeContext],
    ) -> list[TriageResult]:
        """Triage aligned sequences of findings and extracted contexts."""
        if len(findings) != len(contexts):
            raise ValueError(
                f"Length mismatch: {len(findings)} findings vs {len(contexts)} contexts."
            )
        return [
            self.triage_finding(finding, context)
            for finding, context in zip(findings, contexts, strict=True)
        ]
