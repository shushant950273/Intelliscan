"""JSON scan report builder and writer enforcing Zero Silent Drops."""

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from intelliscan.core.models import (
    CodeContext,
    Finding,
    ReportMetadata,
    ScanReport,
    ScanSummary,
    TriageResult,
    Verdict,
)


class ReportGenerator:
    """Compiles scan findings, code contexts, and triage results into a ScanReport."""

    def build_report(
        self,
        *,
        target_repo: Path | str,
        rule_packs: Sequence[str],
        scanner_version: str,
        model_id_configured: str,
        findings: Sequence[Finding],
        contexts: Sequence[CodeContext],
        triage_results: Sequence[TriageResult],
        total_files_scanned: int | None = None,
        execution_duration_seconds: float = 0.0,
        report_id: str | None = None,
        timestamp: str | None = None,
    ) -> ScanReport:
        """Build a validated ``ScanReport`` while enforcing Zero Silent Drops."""
        self._validate_zero_silent_drops(findings, contexts, triage_results)

        true_positives = sum(
            1 for r in triage_results if r.verdict is Verdict.TRUE_POSITIVE
        )
        false_positives = sum(
            1 for r in triage_results if r.verdict is Verdict.FALSE_POSITIVE
        )
        uncertain = sum(1 for r in triage_results if r.verdict is Verdict.UNCERTAIN)

        summary = ScanSummary(
            total_findings=len(findings),
            true_positives=true_positives,
            false_positives=false_positives,
            uncertain=uncertain,
        )
        if summary.total_findings != len(findings):
            raise ValueError("Report summary total_findings does not match findings count.")

        models_used = list(dict.fromkeys(r.model_id_used for r in triage_results))
        files_count = (
            total_files_scanned
            if total_files_scanned is not None
            else len({f.file_path.as_posix() for f in findings})
        )

        metadata = ReportMetadata(
            model_id_configured=model_id_configured,
            models_used=models_used,
            rule_packs=list(rule_packs),
            scanner_version=scanner_version,
            total_files_scanned=files_count,
            execution_duration_seconds=round(float(execution_duration_seconds), 4),
        )

        return ScanReport(
            report_id=report_id or str(uuid4()),
            timestamp=timestamp or datetime.now(UTC).isoformat(),
            target_directory=str(Path(target_repo).resolve()),
            metadata=metadata,
            summary=summary,
            findings=list(findings),
            contexts=list(contexts),
            triage_results=list(triage_results),
        )

    def write_json(self, report: ScanReport, output_path: Path | str) -> Path:
        """Serialize ``report`` as formatted JSON on disk and return the written path."""
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return destination

    @staticmethod
    def _validate_zero_silent_drops(
        findings: Sequence[Finding],
        contexts: Sequence[CodeContext],
        triage_results: Sequence[TriageResult],
    ) -> None:
        """Ensure every Finding has a matching CodeContext and TriageResult."""
        if len(findings) != len(contexts):
            raise ValueError(
                f"Zero-silent-drop check failed: {len(findings)} findings vs "
                f"{len(contexts)} contexts."
            )
        if len(findings) != len(triage_results):
            raise ValueError(
                f"Zero-silent-drop check failed: {len(findings)} findings vs "
                f"{len(triage_results)} triage results."
            )

        finding_ids = [f.finding_id for f in findings]
        context_ids = {c.finding_id for c in contexts}
        triage_ids = {r.finding_id for r in triage_results}

        missing_contexts = [fid for fid in finding_ids if fid not in context_ids]
        if missing_contexts:
            raise ValueError(
                f"Missing CodeContext for finding_id(s): {missing_contexts[:3]}"
            )

        missing_triage = [fid for fid in finding_ids if fid not in triage_ids]
        if missing_triage:
            raise ValueError(
                f"Missing TriageResult for finding_id(s): {missing_triage[:3]}"
            )
