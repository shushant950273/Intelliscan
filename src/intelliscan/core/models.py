"""Core domain data models for IntelliScan.

All models are immutable Pydantic schemas shared across core modules and
serialized to JSON for the CLI and dashboard layers.
"""

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Verdict(str, Enum):
    """Three-way triage classification for a SAST finding."""

    TRUE_POSITIVE = "TRUE_POSITIVE"
    FALSE_POSITIVE = "FALSE_POSITIVE"
    UNCERTAIN = "UNCERTAIN"


class Finding(BaseModel):
    """Individual security finding parsed from a SAST scanner."""

    model_config = ConfigDict(frozen=True)

    finding_id: str
    rule_id: str
    file_path: Path
    start_line: int
    end_line: int
    start_col: int
    end_col: int
    message: str
    severity: str
    raw_snippet: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class CodeContext(BaseModel):
    """Structural source code context extracted around a finding."""

    model_config = ConfigDict(frozen=True)

    finding_id: str
    context_type: str
    enclosing_symbol: str | None = None
    start_line: int
    end_line: int
    context_code: str
    module_imports: list[str] = Field(default_factory=list)
    is_test_file: bool = False
    parse_error: bool = False
    error_message: str | None = None


class TriageResult(BaseModel):
    """AI-generated triage assessment conforming to the 3-way verdict schema."""

    model_config = ConfigDict(frozen=True)

    finding_id: str
    verdict: Verdict
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str
    model_id_used: str
    is_fallback_model: bool = False
    prompt_hash: str


class ReportMetadata(BaseModel):
    """Execution metadata recorded for scan reproducibility."""

    model_config = ConfigDict(frozen=True)

    model_id_configured: str
    models_used: list[str]
    rule_packs: list[str]
    scanner_version: str = "unknown"
    total_files_scanned: int
    execution_duration_seconds: float


class ScanSummary(BaseModel):
    """Aggregate verdict counts for a completed scan."""

    model_config = ConfigDict(frozen=True)

    total_findings: int
    true_positives: int
    false_positives: int
    uncertain: int


class ScanReport(BaseModel):
    """Top-level scan report artifact persisted to disk as JSON."""

    model_config = ConfigDict(frozen=True)

    report_id: str
    timestamp: str
    target_directory: str
    metadata: ReportMetadata
    summary: ScanSummary
    findings: list[Finding]
    contexts: list[CodeContext] = Field(default_factory=list)
    triage_results: list[TriageResult]

