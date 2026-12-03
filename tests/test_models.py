"""Unit tests for IntelliScan core Pydantic domain models."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from intelliscan.core.models import (
    CodeContext,
    Finding,
    ReportMetadata,
    ScanReport,
    ScanSummary,
    TriageResult,
    Verdict,
)


def test_verdict_enum_values() -> None:
    """Verdict enum exposes the three expected triage states."""
    assert Verdict.TRUE_POSITIVE.value == "TRUE_POSITIVE"
    assert Verdict.FALSE_POSITIVE.value == "FALSE_POSITIVE"
    assert Verdict.UNCERTAIN.value == "UNCERTAIN"


def test_triage_result_confidence_bounds() -> None:
    """TriageResult rejects confidence scores outside [0.0, 1.0]."""
    valid = TriageResult(
        finding_id="abc123",
        verdict=Verdict.TRUE_POSITIVE,
        confidence=0.95,
        explanation="User input reaches eval() without sanitization.",
        model_id_used="gemini-2.5-flash",
        is_fallback_model=False,
        prompt_hash="deadbeef",
    )
    assert valid.verdict is Verdict.TRUE_POSITIVE

    with pytest.raises(ValidationError):
        TriageResult(
            finding_id="abc123",
            verdict=Verdict.UNCERTAIN,
            confidence=1.5,
            explanation="Invalid confidence.",
            model_id_used="gemini-2.5-flash",
            prompt_hash="deadbeef",
        )


def test_scan_report_roundtrip() -> None:
    """ScanReport serializes to JSON and validates back cleanly."""
    finding = Finding(
        finding_id="f1",
        rule_id="python.lang.security.audit.eval-detected",
        file_path=Path("app/routes.py"),
        start_line=10,
        end_line=10,
        start_col=1,
        end_col=20,
        message="Avoid eval().",
        severity="ERROR",
        raw_snippet="eval(x)",
    )
    context = CodeContext(
        finding_id="f1",
        context_type="FUNCTION",
        enclosing_symbol="run_calc",
        start_line=8,
        end_line=12,
        context_code="def run_calc(x):\n    return eval(x)",
        module_imports=[],
        is_test_file=False,
    )
    triage = TriageResult(
        finding_id="f1",
        verdict=Verdict.TRUE_POSITIVE,
        confidence=0.9,
        explanation="Direct eval on input.",
        model_id_used="gemini-2.5-flash",
        prompt_hash="hash1",
    )
    report = ScanReport(
        report_id="rep-1",
        timestamp="2026-11-12T19:40:00Z",
        target_directory="C:/dev/targets/sample_app",
        metadata=ReportMetadata(
            model_id_configured="gemini-2.5-flash",
            models_used=["gemini-2.5-flash"],
            rule_packs=["p/python"],
            total_files_scanned=1,
            execution_duration_seconds=1.2,
        ),
        summary=ScanSummary(
            total_findings=1,
            true_positives=1,
            false_positives=0,
            uncertain=0,
        ),
        findings=[finding],
        triage_results=[triage],
    )

    assert context.finding_id == finding.finding_id
    loaded = ScanReport.model_validate_json(report.model_dump_json())
    assert loaded.summary.total_findings == 1
    assert loaded.triage_results[0].verdict is Verdict.TRUE_POSITIVE

