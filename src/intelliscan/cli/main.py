"""Typer CLI entry point for IntelliScan."""

import subprocess
import time
from pathlib import Path
from typing import Annotated, Any

import typer
from dotenv import load_dotenv

import intelliscan
from intelliscan.core.context import AstContextExtractor
from intelliscan.core.llm import (
    DEFAULT_CACHE_DIR,
    CachedLLMProvider,
    GeminiLLMProvider,
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    RetryingLLMProvider,
)
from intelliscan.core.report import ReportGenerator
from intelliscan.core.scanner import (
    DEFAULT_RULE_PACKS,
    SastScanner,
    ScannerError,
    SemgrepScanner,
)
from intelliscan.core.triage import TriageEngine

app = typer.Typer(
    name="intelliscan",
    help="IntelliScan: AI-assisted DevSecOps triage for SAST alerts.",
    no_args_is_help=True,
)


class _CacheHitCounterProvider(LLMProvider):
    """Lightweight CLI proxy that counts cache hits without altering core schemas."""

    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner
        self.cache_hits = 0

    def get_model_id(self) -> str:
        return self.inner.get_model_id()

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[Any],
        *,
        system_prompt: str | None = None,
        prompt_version: str = "v1",
    ) -> LLMResponse[Any]:
        response = self.inner.generate_structured(
            prompt,
            response_schema,
            system_prompt=system_prompt,
            prompt_version=prompt_version,
        )
        if response.cached:
            self.cache_hits += 1
        return response


def _build_scanner() -> SastScanner:
    """Create the default SAST scanner adapter."""
    return SemgrepScanner()


def _detect_scanner_version(scanner: SastScanner) -> str:
    """Best-effort detection of the underlying scanner version string."""
    if not isinstance(scanner, SemgrepScanner):
        return "custom"
    exe = scanner._resolve_executable()
    if exe is None:
        return "unknown"
    try:
        completed = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
            shell=False,
        )
        if completed.returncode == 0 and completed.stdout.strip():
            return completed.stdout.strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def _build_llm_provider(
    *,
    model: str | None,
    fallback_model: str | None,
    cache_dir: Path,
    use_cache: bool,
) -> LLMProvider:
    """Compose Gemini -> Retrying -> optional Cached LLMProvider stack."""
    primary = GeminiLLMProvider(model_id=model)
    fallback = GeminiLLMProvider(model_id=fallback_model) if fallback_model else None
    retrying: LLMProvider = RetryingLLMProvider(primary=primary, fallback=fallback)
    if use_cache:
        return CachedLLMProvider(inner=retrying, cache_dir=cache_dir)
    return retrying


def _count_target_files(target_path: Path) -> int:
    """Count Python and HTML source files under ``target_path``."""
    return sum(
        1
        for path in target_path.rglob("*")
        if path.is_file() and path.suffix.lower() in {".py", ".html"}
    )


@app.callback()
def main() -> None:
    """IntelliScan CLI root."""


@app.command()
def version() -> None:
    """Print the installed IntelliScan version."""
    ver = getattr(intelliscan, "__version__", "0.1.0")
    typer.echo(f"intelliscan {ver}")


@app.command()
def scan(
    target_path: Annotated[
        Path,
        typer.Argument(help="Local repository or folder path to scan."),
    ],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Destination path for the JSON ScanReport."),
    ] = Path("scan_report.json"),
    rule_pack: Annotated[
        list[str] | None,
        typer.Option("--rule-pack", "-r", help="Semgrep rule pack (repeatable)."),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help="Primary Gemini model ID (overrides GEMINI_MODEL)."),
    ] = None,
    fallback_model: Annotated[
        str | None,
        typer.Option("--fallback-model", help="Optional fallback Gemini model ID."),
    ] = None,
    cache_dir: Annotated[
        Path,
        typer.Option("--cache-dir", help="On-disk LLM cache directory."),
    ] = DEFAULT_CACHE_DIR,
    no_cache: Annotated[
        bool,
        typer.Option("--no-cache", help="Disable on-disk LLM response caching."),
    ] = False,
    confidence_threshold: Annotated[
        float,
        typer.Option(
            "--confidence-threshold",
            min=0.0,
            max=1.0,
            help="Minimum confidence for TP/FP verdicts; lower scores become UNCERTAIN.",
        ),
    ] = 0.70,
) -> None:
    """Scan a local codebase, extract AST context, triage findings, and export JSON."""
    load_dotenv()

    if not target_path.exists() or not target_path.is_dir():
        typer.secho(
            f"Error: Target directory does not exist: '{target_path}'",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    scanner = _build_scanner()
    if not scanner.is_available():
        typer.secho(
            "Error: Semgrep CLI is not installed or not executable. "
            "Install Semgrep inside your virtual environment and retry.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        raw_provider = _build_llm_provider(
            model=model,
            fallback_model=fallback_model,
            cache_dir=cache_dir,
            use_cache=not no_cache,
        )
    except LLMProviderError as exc:
        typer.secho(
            f"Error: LLM provider configuration failed: {exc}",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1) from exc

    counted_provider = _CacheHitCounterProvider(raw_provider)
    active_packs = list(rule_pack) if rule_pack else list(DEFAULT_RULE_PACKS)
    started = time.perf_counter()

    try:
        findings = scanner.scan(target_path, rule_packs=active_packs)
    except ScannerError as exc:
        typer.secho(f"Error: SAST scan failed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    extractor = AstContextExtractor()
    contexts = [extractor.extract_context(finding, scan_root=target_path) for finding in findings]

    engine = TriageEngine(
        llm_provider=counted_provider,
        confidence_threshold=confidence_threshold,
    )
    triage_results = engine.triage_all(findings, contexts)

    elapsed = time.perf_counter() - started
    generator = ReportGenerator()
    report = generator.build_report(
        target_repo=target_path,
        rule_packs=active_packs,
        scanner_version=_detect_scanner_version(scanner),
        model_id_configured=counted_provider.get_model_id(),
        findings=findings,
        contexts=contexts,
        triage_results=triage_results,
        total_files_scanned=_count_target_files(target_path),
        execution_duration_seconds=elapsed,
    )
    written_path = generator.write_json(report, output)

    summary = report.summary
    typer.echo("")
    typer.echo("IntelliScan Summary")
    typer.echo("-------------------")
    typer.echo(f"Total Findings  : {summary.total_findings}")
    typer.echo(f"True Positive   : {summary.true_positives}")
    typer.echo(f"False Positive  : {summary.false_positives}")
    typer.echo(f"Uncertain       : {summary.uncertain}")
    typer.echo(f"Cache Hits      : {counted_provider.cache_hits}")
    typer.echo(f"Report Saved To : {written_path}")
