"""Offline unit and integration tests for ReportGenerator and Typer CLI."""

from collections.abc import Sequence
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest
from typer.testing import CliRunner

from intelliscan.cli.main import app
from intelliscan.core.llm import (
    CachedLLMProvider,
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    compute_prompt_hash,
)
from intelliscan.core.models import (
    CodeContext,
    Finding,
    ScanReport,
    TriageResult,
    Verdict,
)
from intelliscan.core.report import ReportGenerator
from intelliscan.core.scanner import SastScanner
from intelliscan.core.triage import TriageDecisionSchema


def _sample_finding(finding_id: str, rel_path: str = "app.py", start_line: int = 4) -> Finding:
    return Finding(
        finding_id=finding_id,
        rule_id="python.lang.security.audit.eval-detected",
        file_path=Path(rel_path),
        start_line=start_line,
        end_line=start_line,
        start_col=5,
        end_col=20,
        message="Avoid eval().",
        severity="ERROR",
        raw_snippet="requires login",
    )


def _sample_context(finding_id: str) -> CodeContext:
    return CodeContext(
        finding_id=finding_id,
        context_type="FUNCTION",
        enclosing_symbol="handler",
        start_line=1,
        end_line=4,
        context_code="def handler(x):\n    return eval(x)",
        module_imports=[],
        is_test_file=False,
    )


def _sample_triage(finding_id: str, verdict: Verdict, model_id: str = "gemini-2.5-flash") -> TriageResult:
    return TriageResult(
        finding_id=finding_id,
        verdict=verdict,
        confidence=0.90 if verdict is not Verdict.UNCERTAIN else 0.50,
        explanation="Detailed reasoning.",
        model_id_used=model_id,
        is_fallback_model=False,
        prompt_hash="abc123",
    )


def test_report_generator_builds_and_writes_json(tmp_path: Path) -> None:
    """ReportGenerator computes summary counts, metadata, and writes valid JSON."""
    findings = [_sample_finding("f1"), _sample_finding("f2"), _sample_finding("f3")]
    contexts = [_sample_context("f1"), _sample_context("f2"), _sample_context("f3")]
    results = [
        _sample_triage("f1", Verdict.TRUE_POSITIVE),
        _sample_triage("f2", Verdict.FALSE_POSITIVE),
        _sample_triage("f3", Verdict.UNCERTAIN, model_id="gemini-2.5-flash-lite"),
    ]

    generator = ReportGenerator()
    report = generator.build_report(
        target_repo=tmp_path,
        rule_packs=["p/python", "p/secrets"],
        scanner_version="1.181.0",
        model_id_configured="gemini-2.5-flash",
        findings=findings,
        contexts=contexts,
        triage_results=results,
        total_files_scanned=5,
        execution_duration_seconds=1.25,
    )

    assert report.summary.total_findings == 3
    assert report.summary.true_positives == 1
    assert report.summary.false_positives == 1
    assert report.summary.uncertain == 1
    assert report.metadata.models_used == ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    assert report.metadata.scanner_version == "1.181.0"
    assert len(report.contexts) == 3

    out_file = generator.write_json(report, tmp_path / "out" / "scan_report.json")
    assert out_file.is_file()

    loaded = ScanReport.model_validate_json(out_file.read_text(encoding="utf-8"))
    assert loaded.summary == report.summary
    assert len(loaded.findings) == 3


def test_report_generator_enforces_zero_silent_drops(tmp_path: Path) -> None:
    """Mismatched or missing Context/TriageResult entries raise ValueError."""
    generator = ReportGenerator()
    findings = [_sample_finding("f1"), _sample_finding("f2")]

    with pytest.raises(ValueError, match="Zero-silent-drop check failed"):
        generator.build_report(
            target_repo=tmp_path,
            rule_packs=["p/python"],
            scanner_version="1.181.0",
            model_id_configured="gemini-2.5-flash",
            findings=findings,
            contexts=[_sample_context("f1")],
            triage_results=[
                _sample_triage("f1", Verdict.TRUE_POSITIVE),
                _sample_triage("f2", Verdict.UNCERTAIN),
            ],
        )

    with pytest.raises(ValueError, match="Missing TriageResult"):
        generator.build_report(
            target_repo=tmp_path,
            rule_packs=["p/python"],
            scanner_version="1.181.0",
            model_id_configured="gemini-2.5-flash",
            findings=findings,
            contexts=[_sample_context("f1"), _sample_context("f2")],
            triage_results=[
                _sample_triage("f1", Verdict.TRUE_POSITIVE),
                _sample_triage("f-wrong", Verdict.UNCERTAIN),
            ],
        )


class _FakeScanner(SastScanner):
    def __init__(self, findings: list[Finding], available: bool = True) -> None:
        self._findings = findings
        self._available = available

    def is_available(self) -> bool:
        return self._available

    def scan(
        self,
        target_path: Path,
        rule_packs: Sequence[str] | None = None,
    ) -> list[Finding]:
        return list(self._findings)


class _FakeLLM(LLMProvider):
    def __init__(self, decisions: list[TriageDecisionSchema]) -> None:
        self._decisions = list(decisions)
        self.calls = 0

    def get_model_id(self) -> str:
        return "fake-gemini"

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[Any],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[Any]:
        decision = self._decisions[self.calls % len(self._decisions)]
        self.calls += 1
        return LLMResponse(
            data=response_schema.model_validate(decision.model_dump()),
            model_id_used="fake-gemini",
            is_fallback_model=False,
            cached=False,
            prompt_hash=compute_prompt_hash(
                prompt,
                system_prompt=system_prompt,
                prompt_version=prompt_version,
            ),
        )


def test_cli_scan_end_to_end_and_cache_hits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """intelliscan scan runs end-to-end, writes ScanReport JSON, and counts cache hits."""
    repo_dir = tmp_path / "sample_repo"
    repo_dir.mkdir()
    (repo_dir / "app.py").write_text(
        dedent(
            """\
            def run(user_input):
                return eval(user_input)
            """
        ),
        encoding="utf-8",
    )
    (repo_dir / "test_dummy.py").write_text(
        dedent(
            """\
            def test_example():
                password = "dummy"
                return password
            """
        ),
        encoding="utf-8",
    )

    fake_findings = [
        _sample_finding("f-tp", rel_path="app.py", start_line=2),
        _sample_finding("f-fp", rel_path="test_dummy.py", start_line=2),
    ]
    fake_llm = _FakeLLM(
        [
            TriageDecisionSchema(
                verdict=Verdict.TRUE_POSITIVE,
                confidence=0.95,
                explanation="Direct eval on user input.",
            ),
            TriageDecisionSchema(
                verdict=Verdict.FALSE_POSITIVE,
                confidence=0.92,
                explanation="Dummy credential inside test file.",
            ),
        ]
    )

    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("intelliscan.cli.main._build_scanner", lambda: _FakeScanner(fake_findings))
    monkeypatch.setattr("intelliscan.cli.main._detect_scanner_version", lambda _: "1.181.0-fake")
    monkeypatch.setattr(
        "intelliscan.cli.main._build_llm_provider",
        lambda **kwargs: (
            CachedLLMProvider(fake_llm, cache_dir=kwargs["cache_dir"])
            if kwargs["use_cache"]
            else fake_llm
        ),
    )

    runner = CliRunner()
    out_path = tmp_path / "report.json"

    # First run: cache misses -> 2 LLM calls, 0 cache hits
    res1 = runner.invoke(
        app,
        ["scan", str(repo_dir), "--output", str(out_path), "--cache-dir", str(cache_dir)],
    )
    assert res1.exit_code == 0, res1.output
    assert "Total Findings  : 2" in res1.output
    assert "True Positive   : 1" in res1.output
    assert "False Positive  : 1" in res1.output
    assert "Uncertain       : 0" in res1.output
    assert "Cache Hits      : 0" in res1.output
    assert fake_llm.calls == 2

    loaded = ScanReport.model_validate_json(out_path.read_text(encoding="utf-8"))
    assert loaded.summary.total_findings == 2
    assert loaded.metadata.total_files_scanned == 2

    # Second run: cache hits -> still 2 total LLM calls, 2 cache hits
    res2 = runner.invoke(
        app,
        ["scan", str(repo_dir), "--output", str(out_path), "--cache-dir", str(cache_dir)],
    )
    assert res2.exit_code == 0, res2.output
    assert "Cache Hits      : 2" in res2.output
    assert fake_llm.calls == 2


def test_cli_error_paths_and_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CLI exits cleanly with informative errors for missing dir, scanner, or API key."""
    runner = CliRunner()

    ver = runner.invoke(app, ["version"])
    assert ver.exit_code == 0
    assert "intelliscan" in ver.output

    # Missing target directory
    res_missing = runner.invoke(app, ["scan", str(tmp_path / "nope")])
    assert res_missing.exit_code == 1
    assert "does not exist" in res_missing.output

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    # Semgrep unavailable
    monkeypatch.setattr(
        "intelliscan.cli.main._build_scanner",
        lambda: _FakeScanner([], available=False),
    )
    res_no_semgrep = runner.invoke(app, ["scan", str(repo_dir)])
    assert res_no_semgrep.exit_code == 1
    assert "Semgrep CLI is not installed" in res_no_semgrep.output

    # Missing GEMINI_API_KEY
    monkeypatch.setattr(
        "intelliscan.cli.main._build_scanner",
        lambda: _FakeScanner([], available=True),
    )

    def raise_missing_key(**kwargs: Any) -> Any:
        raise LLMProviderError("GEMINI_API_KEY is missing")

    monkeypatch.setattr("intelliscan.cli.main._build_llm_provider", raise_missing_key)
    res_no_key = runner.invoke(app, ["scan", str(repo_dir)])
    assert res_no_key.exit_code == 1
    assert "GEMINI_API_KEY is missing" in res_no_key.output
