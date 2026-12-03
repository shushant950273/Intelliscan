"""Unit and integration tests for the Semgrep JSON parser."""

import json
from pathlib import Path

import pytest

from intelliscan.core.scanner import (
    SemgrepParseError,
    compute_finding_id,
    normalize_finding_path,
    parse_semgrep_output,
)

FIXTURE_SMALL = Path(__file__).parent / "fixtures" / "semgrep_small.json"
PYGOAT_REPORT = Path(__file__).resolve().parent.parent / "results" / "pygoat_3packs.json"


def test_parse_small_fixture_happy_path() -> None:
    """Parser loads 3 findings from the fixture, including one with missing metadata."""
    findings = parse_semgrep_output(FIXTURE_SMALL, scan_root="C:\\dev\\targets\\sample_app")

    assert len(findings) == 3

    first = findings[0]
    assert first.rule_id == "python.lang.security.audit.eval-detected"
    assert first.file_path.as_posix() == "app/routes.py"
    assert first.start_line == 12
    assert first.end_line == 12
    assert first.start_col == 5
    assert first.end_col == 25
    assert first.severity == "ERROR"
    assert first.metadata["cwe"] == ["CWE-95: Eval Injection"]

    # Second finding has metadata without 'cwe'
    second = findings[1]
    assert second.file_path.as_posix() == "utils/crypto.py"
    assert "cwe" not in second.metadata

    # Third finding has no 'metadata' key at all
    third = findings[2]
    assert third.file_path.as_posix() == "config/settings.py"
    assert third.metadata == {}
    assert third.severity == "INFO"


def test_parse_dict_input() -> None:
    """Parser accepts an already-loaded dict in addition to a file path."""
    payload = json.loads(FIXTURE_SMALL.read_text(encoding="utf-8"))
    findings = parse_semgrep_output(payload, scan_root="C:/dev/targets/sample_app")
    assert len(findings) == 3


def test_parse_empty_results() -> None:
    """Empty Semgrep results list returns an empty list."""
    assert parse_semgrep_output({"version": "1.181.0", "results": []}) == []


def test_malformed_and_non_semgrep_json(tmp_path: Path) -> None:
    """Malformed JSON, missing files, and non-Semgrep dicts raise SemgrepParseError."""
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(SemgrepParseError, match="Malformed JSON"):
        parse_semgrep_output(bad_json)

    missing_file = tmp_path / "does_not_exist.json"
    with pytest.raises(SemgrepParseError, match="Failed to read"):
        parse_semgrep_output(missing_file)

    with pytest.raises(SemgrepParseError, match="Non-Semgrep JSON"):
        parse_semgrep_output({"unexpected": []})

    with pytest.raises(SemgrepParseError, match="missing a valid 'check_id'"):
        parse_semgrep_output({"results": [{"path": "a.py"}]})


def test_finding_id_is_deterministic() -> None:
    """The same alert always produces the same finding_id across runs."""
    run1 = parse_semgrep_output(FIXTURE_SMALL, scan_root="C:/dev/targets/sample_app")
    run2 = parse_semgrep_output(FIXTURE_SMALL, scan_root="C:\\dev\\targets\\sample_app")

    assert [f.finding_id for f in run1] == [f.finding_id for f in run2]
    assert run1[0].finding_id == compute_finding_id(
        "app/routes.py",
        "python.lang.security.audit.eval-detected",
        12,
    )
    assert len({f.finding_id for f in run1}) == 3


def test_path_normalization_windows_and_relative() -> None:
    """Windows backslashes and scan_root prefixes normalize to relative POSIX paths."""
    p1 = normalize_finding_path(
        "C:\\dev\\targets\\pygoat\\challenge\\views.py",
        scan_root="C:\\dev\\targets\\pygoat\\",
    )
    p2 = normalize_finding_path(
        "c:/dev/targets/pygoat/challenge/views.py",
        scan_root="C:/dev/targets/pygoat",
    )
    p3 = normalize_finding_path(".\\app\\main.py")

    assert p1.as_posix() == "challenge/views.py"
    assert p2.as_posix() == "challenge/views.py"
    assert p3.as_posix() == "app/main.py"


@pytest.mark.skipif(
    not PYGOAT_REPORT.exists(),
    reason="results/pygoat_3packs.json not present (gitignored local artifact).",
)
def test_parse_pygoat_3packs_integration() -> None:
    """Integration test: parse local PyGoat 3-pack Semgrep JSON (84 findings)."""
    findings = parse_semgrep_output(PYGOAT_REPORT, scan_root="C:\\dev\\targets\\pygoat")

    assert len(findings) == 84
    assert all(f.finding_id for f in findings)
    assert all("\\" not in f.file_path.as_posix() for f in findings)
