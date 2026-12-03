"""Dual-view evaluation engine and ground-truth manifest models (EV-01 to EV-05)."""

import json
from collections import defaultdict
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from intelliscan.core.models import ScanReport, TriageResult, Verdict


class GroundTruthLabel(str, Enum):
    """Human ground-truth label assigned blind per labeling guidelines."""

    TRUE_POSITIVE = "TRUE_POSITIVE"
    FALSE_POSITIVE = "FALSE_POSITIVE"
    AMBIGUOUS = "AMBIGUOUS"


class GroundTruthEntry(BaseModel):
    """Single manually labeled finding in the ground-truth manifest."""

    model_config = ConfigDict(frozen=True)

    finding_id: str
    rule_id: str
    file_path: str
    line_number: int
    ground_truth: GroundTruthLabel
    justification: str = ""
    labeling_date: str | None = None
    labeler_id: str | None = None


class GroundTruthManifest(BaseModel):
    """Collection of ground-truth entries used to evaluate a ScanReport."""

    model_config = ConfigDict(frozen=True)

    entries: list[GroundTruthEntry] = Field(default_factory=list)


class SafetyMetrics(BaseModel):
    """Conservative Safety View: both TRUE_POSITIVE and UNCERTAIN are kept."""

    model_config = ConfigDict(frozen=True)

    total_evaluated: int
    total_vulnerable: int
    total_false_alarms: int
    kept_count: int
    suppressed_count: int
    uncertain_count: int
    tp: int
    fp: int
    fn: int
    tn: int
    safety_recall: float | None
    precision: float | None
    f1: float | None
    fprr: float | None
    uncertainty_rate: float | None


class DiscriminationMetrics(BaseModel):
    """Resolved-Alert Discrimination View: excludes UNCERTAIN verdicts."""

    model_config = ConfigDict(frozen=True)

    total_evaluated: int
    resolved_count: int
    resolved_coverage: float | None
    fp_before: int
    fp_after: int
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float | None
    recall: float | None
    f1: float | None
    fprr: float | None


class BaselineComparison(BaseModel):
    """Side-by-side comparison of raw Semgrep alerts vs. IntelliScan triage."""

    model_config = ConfigDict(frozen=True)

    semgrep_total_alerts: int
    semgrep_true_positives: int
    semgrep_false_positives: int
    semgrep_precision: float | None
    semgrep_recall: float | None
    intelliscan_kept_alerts: int
    intelliscan_false_positives_kept: int
    intelliscan_suppressed_alerts: int
    alerts_reduced_count: int
    alerts_reduced_rate: float | None


class RuleBreakdown(BaseModel):
    """Stratified dual-view metrics for a single Semgrep rule ID."""

    model_config = ConfigDict(frozen=True)

    rule_id: str
    total_evaluated: int
    ambiguous_count: int
    safety: SafetyMetrics
    discrimination: DiscriminationMetrics


class EvaluationReport(BaseModel):
    """Complete dual-view evaluation output comparing ScanReport vs. GroundTruth."""

    model_config = ConfigDict(frozen=True)

    report_id: str
    total_manifest_entries: int
    evaluated_binary_count: int
    ambiguous_count: int
    ambiguous_rate: float | None
    ambiguous_marked_uncertain: int
    ambiguous_resolved: int
    unlabeled_count: int
    safety: SafetyMetrics
    discrimination: DiscriminationMetrics
    baseline: BaselineComparison
    per_rule: list[RuleBreakdown]


def _safe_div(numerator: float, denominator: float) -> float | None:
    """Divide safely, returning None when denominator is zero."""
    if denominator == 0:
        return None
    return float(numerator) / float(denominator)


def _compute_f1(precision: float | None, recall: float | None) -> float | None:
    """Compute F1 score safely from optional precision and recall."""
    if precision is None or recall is None or (precision + recall) == 0.0:
        return None
    return (2.0 * precision * recall) / (precision + recall)


def _compute_safety_metrics(
    pairs: list[tuple[GroundTruthEntry, TriageResult]],
) -> SafetyMetrics:
    """Compute Conservative Safety View metrics (TP and UNCERTAIN both kept)."""
    total_evaluated = len(pairs)
    total_vulnerable = sum(
        1 for gt, _ in pairs if gt.ground_truth is GroundTruthLabel.TRUE_POSITIVE
    )
    total_false_alarms = total_evaluated - total_vulnerable
    uncertain_count = sum(1 for _, pred in pairs if pred.verdict is Verdict.UNCERTAIN)

    tp = sum(
        1
        for gt, pred in pairs
        if gt.ground_truth is GroundTruthLabel.TRUE_POSITIVE
        and pred.verdict in (Verdict.TRUE_POSITIVE, Verdict.UNCERTAIN)
    )
    fp = sum(
        1
        for gt, pred in pairs
        if gt.ground_truth is GroundTruthLabel.FALSE_POSITIVE
        and pred.verdict in (Verdict.TRUE_POSITIVE, Verdict.UNCERTAIN)
    )
    fn = sum(
        1
        for gt, pred in pairs
        if gt.ground_truth is GroundTruthLabel.TRUE_POSITIVE
        and pred.verdict is Verdict.FALSE_POSITIVE
    )
    tn = sum(
        1
        for gt, pred in pairs
        if gt.ground_truth is GroundTruthLabel.FALSE_POSITIVE
        and pred.verdict is Verdict.FALSE_POSITIVE
    )

    safety_recall = _safe_div(tp, total_vulnerable)
    precision = _safe_div(tp, tp + fp)
    f1 = _compute_f1(precision, safety_recall)
    fprr = _safe_div(total_false_alarms - fp, total_false_alarms)
    uncertainty_rate = _safe_div(uncertain_count, total_evaluated)

    return SafetyMetrics(
        total_evaluated=total_evaluated,
        total_vulnerable=total_vulnerable,
        total_false_alarms=total_false_alarms,
        kept_count=tp + fp,
        suppressed_count=fn + tn,
        uncertain_count=uncertain_count,
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        safety_recall=safety_recall,
        precision=precision,
        f1=f1,
        fprr=fprr,
        uncertainty_rate=uncertainty_rate,
    )


def _compute_discrimination_metrics(
    pairs: list[tuple[GroundTruthEntry, TriageResult]],
) -> DiscriminationMetrics:
    """Compute Resolved-Alert Discrimination View metrics (excluding UNCERTAIN)."""
    total_evaluated = len(pairs)
    resolved = [
        (gt, pred) for gt, pred in pairs if pred.verdict is not Verdict.UNCERTAIN
    ]
    resolved_count = len(resolved)

    tp = sum(
        1
        for gt, pred in resolved
        if gt.ground_truth is GroundTruthLabel.TRUE_POSITIVE
        and pred.verdict is Verdict.TRUE_POSITIVE
    )
    fp = sum(
        1
        for gt, pred in resolved
        if gt.ground_truth is GroundTruthLabel.FALSE_POSITIVE
        and pred.verdict is Verdict.TRUE_POSITIVE
    )
    fn = sum(
        1
        for gt, pred in resolved
        if gt.ground_truth is GroundTruthLabel.TRUE_POSITIVE
        and pred.verdict is Verdict.FALSE_POSITIVE
    )
    tn = sum(
        1
        for gt, pred in resolved
        if gt.ground_truth is GroundTruthLabel.FALSE_POSITIVE
        and pred.verdict is Verdict.FALSE_POSITIVE
    )

    fp_before = tn + fp
    fp_after = fp
    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _compute_f1(precision, recall)
    fprr = _safe_div(fp_before - fp_after, fp_before)
    resolved_coverage = _safe_div(resolved_count, total_evaluated)

    return DiscriminationMetrics(
        total_evaluated=total_evaluated,
        resolved_count=resolved_count,
        resolved_coverage=resolved_coverage,
        fp_before=fp_before,
        fp_after=fp_after,
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=precision,
        recall=recall,
        f1=f1,
        fprr=fprr,
    )


def load_ground_truth(path: Path | str) -> GroundTruthManifest:
    """Load a ground-truth manifest from either ``{"entries": [...]}`` or a JSON list."""
    manifest_path = Path(path)
    try:
        raw_text = manifest_path.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to load ground-truth file '{manifest_path}': {exc}") from exc

    try:
        if isinstance(payload, list):
            return GroundTruthManifest(
                entries=[GroundTruthEntry.model_validate(item) for item in payload]
            )
        return GroundTruthManifest.model_validate(payload)
    except ValidationError as exc:
        raise ValueError(f"Invalid ground-truth schema in '{manifest_path}': {exc}") from exc


def evaluate_report(
    report: ScanReport,
    manifest: GroundTruthManifest,
) -> EvaluationReport:
    """Evaluate a ``ScanReport`` against a ``GroundTruthManifest`` using dual views.

    Args:
        report: Completed ``ScanReport`` containing findings and triage results.
        manifest: Ground-truth labels matched by ``finding_id``.

    Returns:
        Structured ``EvaluationReport`` with conservative safety metrics,
        resolved-alert discrimination metrics, baseline comparison, and per-rule stats.

    Raises:
        ValueError: If the manifest contains duplicate ``finding_id`` entries or
            references any ``finding_id`` missing from ``report.triage_results``.
    """
    results_by_id = {res.finding_id: res for res in report.triage_results}
    manifest_ids = [entry.finding_id for entry in manifest.entries]
    if len(manifest_ids) != len(set(manifest_ids)):
        raise ValueError("Ground-truth manifest contains duplicate finding_id entries.")

    missing_from_report = [fid for fid in manifest_ids if fid not in results_by_id]
    if missing_from_report:
        raise ValueError(
            "Ground-truth manifest references finding_id(s) missing from ScanReport: "
            f"{missing_from_report[:5]}"
        )

    matched_set = set(manifest_ids)
    unlabeled_count = sum(1 for fid in results_by_id if fid not in matched_set)

    ambiguous_entries = [
        entry
        for entry in manifest.entries
        if entry.ground_truth is GroundTruthLabel.AMBIGUOUS
    ]
    ambiguous_marked_uncertain = sum(
        1
        for entry in ambiguous_entries
        if results_by_id[entry.finding_id].verdict is Verdict.UNCERTAIN
    )
    ambiguous_resolved = len(ambiguous_entries) - ambiguous_marked_uncertain

    binary_pairs = [
        (entry, results_by_id[entry.finding_id])
        for entry in manifest.entries
        if entry.ground_truth is not GroundTruthLabel.AMBIGUOUS
    ]

    safety = _compute_safety_metrics(binary_pairs)
    discrimination = _compute_discrimination_metrics(binary_pairs)

    alerts_reduced_count = safety.total_evaluated - safety.kept_count
    baseline = BaselineComparison(
        semgrep_total_alerts=safety.total_evaluated,
        semgrep_true_positives=safety.total_vulnerable,
        semgrep_false_positives=safety.total_false_alarms,
        semgrep_precision=_safe_div(safety.total_vulnerable, safety.total_evaluated),
        semgrep_recall=1.0 if safety.total_vulnerable > 0 else None,
        intelliscan_kept_alerts=safety.kept_count,
        intelliscan_false_positives_kept=safety.fp,
        intelliscan_suppressed_alerts=safety.suppressed_count,
        alerts_reduced_count=alerts_reduced_count,
        alerts_reduced_rate=_safe_div(alerts_reduced_count, safety.total_evaluated),
    )

    by_rule_binary: dict[str, list[tuple[GroundTruthEntry, TriageResult]]] = defaultdict(list)
    by_rule_ambiguous: dict[str, int] = defaultdict(int)
    for entry in manifest.entries:
        if entry.ground_truth is GroundTruthLabel.AMBIGUOUS:
            by_rule_ambiguous[entry.rule_id] += 1
        else:
            by_rule_binary[entry.rule_id].append((entry, results_by_id[entry.finding_id]))

    all_rule_ids = sorted(
        set(by_rule_binary) | set(by_rule_ambiguous),
        key=lambda rid: (-len(by_rule_binary[rid]), rid),
    )
    per_rule = [
        RuleBreakdown(
            rule_id=rid,
            total_evaluated=len(by_rule_binary[rid]),
            ambiguous_count=by_rule_ambiguous[rid],
            safety=_compute_safety_metrics(by_rule_binary[rid]),
            discrimination=_compute_discrimination_metrics(by_rule_binary[rid]),
        )
        for rid in all_rule_ids
    ]

    total_manifest = len(manifest.entries)
    return EvaluationReport(
        report_id=report.report_id,
        total_manifest_entries=total_manifest,
        evaluated_binary_count=len(binary_pairs),
        ambiguous_count=len(ambiguous_entries),
        ambiguous_rate=_safe_div(len(ambiguous_entries), total_manifest),
        ambiguous_marked_uncertain=ambiguous_marked_uncertain,
        ambiguous_resolved=ambiguous_resolved,
        unlabeled_count=unlabeled_count,
        safety=safety,
        discrimination=discrimination,
        baseline=baseline,
        per_rule=per_rule,
    )
