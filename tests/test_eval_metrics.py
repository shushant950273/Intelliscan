"""Unit and CLI tests for the dual-view evaluation engine (Step 6)."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from intelliscan.cli.main import app
from intelliscan.core.eval import (
    EvaluationReport,
    GroundTruthEntry,
    GroundTruthLabel,
    GroundTruthManifest,
    evaluate_report,
    load_ground_truth,
)
from intelliscan.core.models import (
    Finding,
    ReportMetadata,
    ScanReport,
    ScanSummary,
    TriageResult,
    Verdict,
)


def _make_report(items: list[tuple[str, str, Verdict]]) -> ScanReport:
    """Build a ScanReport from ``(finding_id, rule_id, predicted_verdict)`` tuples."""
    findings = [
        Finding(
            finding_id=fid,
            rule_id=rid,
            file_path=Path("app.py"),
            start_line=idx + 1,
            end_line=idx + 1,
            start_col=1,
            end_col=10,
            message="Test finding",
            severity="WARNING",
        )
        for idx, (fid, rid, _) in enumerate(items)
    ]
    triage_results = [
        TriageResult(
            finding_id=fid,
            verdict=verdict,
            confidence=0.90 if verdict is not Verdict.UNCERTAIN else 0.50,
            explanation="Reasoning",
            model_id_used="gemini-2.5-flash",
            prompt_hash="hash",
        )
        for fid, _, verdict in items
    ]
    return ScanReport(
        report_id="rep-eval-1",
        timestamp="2026-12-03T00:00:00Z",
        target_directory="C:/dev/targets/sample",
        metadata=ReportMetadata(
            model_id_configured="gemini-2.5-flash",
            models_used=["gemini-2.5-flash"],
            rule_packs=["p/python"],
            scanner_version="1.181.0",
            total_files_scanned=1,
            execution_duration_seconds=1.0,
        ),
        summary=ScanSummary(
            total_findings=len(findings),
            true_positives=sum(1 for _, _, v in items if v is Verdict.TRUE_POSITIVE),
            false_positives=sum(1 for _, _, v in items if v is Verdict.FALSE_POSITIVE),
            uncertain=sum(1 for _, _, v in items if v is Verdict.UNCERTAIN),
        ),
        findings=findings,
        triage_results=triage_results,
    )


def _make_entry(
    fid: str,
    rid: str,
    label: GroundTruthLabel,
) -> GroundTruthEntry:
    return GroundTruthEntry(
        finding_id=fid,
        rule_id=rid,
        file_path="app.py",
        line_number=1,
        ground_truth=label,
        justification="Checked manually.",
    )


def test_dual_view_metrics_and_ambiguous_and_unlabeled_handling() -> None:
    """Verify Conservative Safety, Resolved Discrimination, Ambiguous, and Per-Rule math."""
    # 7 findings in report:
    # - f1: GT=TP, Pred=TP (r1)
    # - f2: GT=TP, Pred=UNCERTAIN (r1)  -> kept in safety view!
    # - f3: GT=TP, Pred=FP (r2)         -> FN
    # - f4: GT=FP, Pred=FP (r1)         -> TN (filtered)
    # - f5: GT=FP, Pred=TP (r2)         -> FP (noise)
    # - f6: GT=FP, Pred=UNCERTAIN (r2)  -> kept as FP in safety view, excluded in resolved
    # - f7: GT=AMBIGUOUS, Pred=UNCERTAIN (r1)
    # - f8: Unlabeled in manifest (Pred=TP, r1)
    report = _make_report(
        [
            ("f1", "rule.a", Verdict.TRUE_POSITIVE),
            ("f2", "rule.a", Verdict.UNCERTAIN),
            ("f3", "rule.b", Verdict.FALSE_POSITIVE),
            ("f4", "rule.a", Verdict.FALSE_POSITIVE),
            ("f5", "rule.b", Verdict.TRUE_POSITIVE),
            ("f6", "rule.b", Verdict.UNCERTAIN),
            ("f7", "rule.a", Verdict.UNCERTAIN),
            ("f8", "rule.a", Verdict.TRUE_POSITIVE),
        ]
    )
    manifest = GroundTruthManifest(
        entries=[
            _make_entry("f1", "rule.a", GroundTruthLabel.TRUE_POSITIVE),
            _make_entry("f2", "rule.a", GroundTruthLabel.TRUE_POSITIVE),
            _make_entry("f3", "rule.b", GroundTruthLabel.TRUE_POSITIVE),
            _make_entry("f4", "rule.a", GroundTruthLabel.FALSE_POSITIVE),
            _make_entry("f5", "rule.b", GroundTruthLabel.FALSE_POSITIVE),
            _make_entry("f6", "rule.b", GroundTruthLabel.FALSE_POSITIVE),
            _make_entry("f7", "rule.a", GroundTruthLabel.AMBIGUOUS),
        ]
    )

    ev = evaluate_report(report, manifest)

    assert ev.total_manifest_entries == 7
    assert ev.evaluated_binary_count == 6
    assert ev.ambiguous_count == 1
    assert ev.ambiguous_rate == pytest.approx(1 / 7)
    assert ev.ambiguous_marked_uncertain == 1
    assert ev.ambiguous_resolved == 0
    assert ev.unlabeled_count == 1

    # Conservative Safety View:
    # TP = f1, f2 -> 2; FP = f5, f6 -> 2; FN = f3 -> 1; TN = f4 -> 1
    assert ev.safety.tp == 2
    assert ev.safety.fp == 2
    assert ev.safety.fn == 1
    assert ev.safety.tn == 1
    assert ev.safety.safety_recall == pytest.approx(2 / 3)
    assert ev.safety.precision == pytest.approx(2 / 4)
    assert ev.safety.fprr == pytest.approx(1 / 3)
    assert ev.safety.uncertainty_rate == pytest.approx(2 / 6)

    # Resolved-Alert Discrimination View (f1, f3, f4, f5):
    # TP = f1 (1), FP = f5 (1), FN = f3 (1), TN = f4 (1)
    assert ev.discrimination.resolved_count == 4
    assert ev.discrimination.resolved_coverage == pytest.approx(4 / 6)
    assert ev.discrimination.tp == 1
    assert ev.discrimination.fp == 1
    assert ev.discrimination.fn == 1
    assert ev.discrimination.tn == 1
    assert ev.discrimination.precision == pytest.approx(0.5)
    assert ev.discrimination.recall == pytest.approx(0.5)
    assert ev.discrimination.f1 == pytest.approx(0.5)
    assert ev.discrimination.fp_before == 2
    assert ev.discrimination.fp_after == 1
    assert ev.discrimination.fprr == pytest.approx(0.5)

    # Baseline comparison
    assert ev.baseline.semgrep_total_alerts == 6
    assert ev.baseline.intelliscan_kept_alerts == 4
    assert ev.baseline.alerts_reduced_count == 2
    assert ev.baseline.alerts_reduced_rate == pytest.approx(2 / 6)

    # Per-rule breakdown (rule.a and rule.b each have 3 binary entries -> sorted alphabetically)
    assert [r.rule_id for r in ev.per_rule] == ["rule.a", "rule.b"]
    assert ev.per_rule[0].ambiguous_count == 1
    assert ev.per_rule[0].safety.safety_recall == pytest.approx(1.0)
    assert ev.per_rule[1].safety.safety_recall == pytest.approx(0.0)


def test_fp_before_zero_and_zero_denominators_return_none() -> None:
    """When there are zero false positives in ground truth, FPRR safely returns None."""
    report = _make_report([("f1", "rule.a", Verdict.TRUE_POSITIVE)])
    manifest = GroundTruthManifest(
        entries=[_make_entry("f1", "rule.a", GroundTruthLabel.TRUE_POSITIVE)]
    )

    ev = evaluate_report(report, manifest)

    assert ev.safety.total_false_alarms == 0
    assert ev.safety.fprr is None
    assert ev.discrimination.fp_before == 0
    assert ev.discrimination.fprr is None
    assert ev.safety.safety_recall == pytest.approx(1.0)


def test_mismatched_manifest_raises_value_error() -> None:
    """Manifest referencing finding_id absent from ScanReport raises ValueError."""
    report = _make_report([("f1", "rule.a", Verdict.TRUE_POSITIVE)])
    manifest = GroundTruthManifest(
        entries=[_make_entry("missing-id", "rule.a", GroundTruthLabel.TRUE_POSITIVE)]
    )

    with pytest.raises(ValueError, match="missing from ScanReport"):
        evaluate_report(report, manifest)


def test_cli_evaluate_command(tmp_path: Path) -> None:
    """intelliscan evaluate prints dual-view metrics and writes optional JSON output."""
    report = _make_report(
        [
            ("f1", "rule.a", Verdict.TRUE_POSITIVE),
            ("f2", "rule.a", Verdict.FALSE_POSITIVE),
        ]
    )
    report_path = tmp_path / "scan_report.json"
    report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    gt_path = tmp_path / "ground_truth.json"
    gt_payload = [
        _make_entry("f1", "rule.a", GroundTruthLabel.TRUE_POSITIVE).model_dump(),
        _make_entry("f2", "rule.a", GroundTruthLabel.FALSE_POSITIVE).model_dump(),
    ]
    gt_path.write_text(json.dumps(gt_payload), encoding="utf-8")

    # Verify list-format ground truth loads cleanly
    loaded_manifest = load_ground_truth(gt_path)
    assert len(loaded_manifest.entries) == 2

    eval_out = tmp_path / "eval_report.json"
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "evaluate",
            "--report",
            str(report_path),
            "--ground-truth",
            str(gt_path),
            "--output",
            str(eval_out),
        ],
    )

    assert res.exit_code == 0, res.output
    assert "Conservative Safety View" in res.output
    assert "Resolved-Alert Discrimination View" in res.output
    assert "Baseline Comparison" in res.output
    assert "Per-Rule Breakdown" in res.output
    assert eval_out.is_file()

    parsed_eval = EvaluationReport.model_validate_json(eval_out.read_text(encoding="utf-8"))
    assert parsed_eval.safety.safety_recall == pytest.approx(1.0)
    assert parsed_eval.safety.fprr == pytest.approx(1.0)
