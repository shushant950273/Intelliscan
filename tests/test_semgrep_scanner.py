"""Unit tests for SastScanner interface and SemgrepScanner CLI wrapper."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from intelliscan.core.scanner import (
    DEFAULT_RULE_PACKS,
    SastScanner,
    ScannerError,
    SemgrepScanner,
)

FIXTURE_SMALL = Path(__file__).parent / "fixtures" / "semgrep_small.json"


def test_semgrep_scanner_implements_interface() -> None:
    """SemgrepScanner satisfies the abstract SastScanner contract."""
    assert issubclass(SemgrepScanner, SastScanner)
    assert DEFAULT_RULE_PACKS == ("p/python", "p/security-audit", "p/secrets")


def test_is_available_true_and_false(monkeypatch: pytest.MonkeyPatch) -> None:
    """is_available() checks binary resolution and --version exit code."""
    scanner = SemgrepScanner()

    monkeypatch.setattr(scanner, "_resolve_executable", lambda: "semgrep")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=0, stdout="1.181.0\n", stderr=""
        ),
    )
    assert scanner.is_available() is True

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=1, stdout="", stderr="error"
        ),
    )
    assert scanner.is_available() is False

    monkeypatch.setattr(scanner, "_resolve_executable", lambda: None)
    assert scanner.is_available() is False


def test_is_available_handles_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    """is_available() returns False cleanly when subprocess raises OSError."""
    scanner = SemgrepScanner()
    monkeypatch.setattr(scanner, "_resolve_executable", lambda: "semgrep")

    def raise_oserror(*args: Any, **kwargs: Any) -> Any:
        raise OSError("cannot execute")

    monkeypatch.setattr(subprocess, "run", raise_oserror)
    assert scanner.is_available() is False


def test_resolve_executable_falls_back_to_venv_scripts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """_resolve_executable() locates semgrep next to sys.executable if missing from PATH."""
    fake_scripts = tmp_path / "Scripts"
    fake_scripts.mkdir()
    fake_python = fake_scripts / "python.exe"
    fake_python.write_text("", encoding="utf-8")
    fake_semgrep = fake_scripts / "semgrep.exe"
    fake_semgrep.write_text("", encoding="utf-8")

    monkeypatch.setattr("intelliscan.core.scanner.semgrep.shutil.which", lambda _: None)
    monkeypatch.setattr("intelliscan.core.scanner.semgrep.sys.executable", str(fake_python))

    scanner = SemgrepScanner()
    assert scanner._resolve_executable() == str(fake_semgrep)


def test_scan_happy_path_default_packs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """scan() runs semgrep with default 3 packs, --json, shell=False and parses findings."""
    target_dir = tmp_path / "repo"
    target_dir.mkdir()

    raw_payload = json.loads(FIXTURE_SMALL.read_text(encoding="utf-8"))
    # Rewrite paths inside payload to live under target_dir for realistic normalization
    raw_payload["results"][0]["path"] = str(target_dir / "app" / "routes.py")
    raw_payload["results"][1]["path"] = str(target_dir / "utils" / "crypto.py")
    raw_payload["results"][2]["path"] = str(target_dir / "config" / "settings.py")

    captured: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps(raw_payload),
            stderr="",
        )

    scanner = SemgrepScanner(timeout_seconds=120)
    monkeypatch.setattr(scanner, "_resolve_executable", lambda: "/bin/semgrep")
    monkeypatch.setattr(subprocess, "run", fake_run)

    findings = scanner.scan(target_dir)

    assert len(findings) == 3
    assert findings[0].file_path.as_posix() == "app/routes.py"
    assert captured["cmd"] == [
        "/bin/semgrep",
        "scan",
        "--config",
        "p/python",
        "--config",
        "p/security-audit",
        "--config",
        "p/secrets",
        "--json",
        str(target_dir),
    ]
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["timeout"] == 120


def test_scan_custom_rule_packs_and_empty_results(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Custom rule_packs override defaults and empty results return []."""
    target_dir = tmp_path / "repo"
    target_dir.mkdir()
    captured_cmd: list[str] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured_cmd.extend(cmd)
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout='{"version": "1.181.0", "results": []}',
            stderr="",
        )

    scanner = SemgrepScanner()
    monkeypatch.setattr(scanner, "_resolve_executable", lambda: "semgrep")
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert scanner.scan(target_dir, rule_packs=["p/python"]) == []
    assert captured_cmd == ["semgrep", "scan", "--config", "p/python", "--json", str(target_dir)]


def test_scan_error_conditions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """scan() raises ScannerError for bad inputs, missing binary, timeout, exit code, bad JSON."""
    scanner = SemgrepScanner(timeout_seconds=5)

    # 1. Missing target path
    with pytest.raises(ScannerError, match="does not exist"):
        scanner.scan(tmp_path / "missing")

    target_dir = tmp_path / "repo"
    target_dir.mkdir()

    # 2. Empty rule packs
    with pytest.raises(ScannerError, match="At least one Semgrep rule pack"):
        scanner.scan(target_dir, rule_packs=[])

    # 3. Missing executable
    monkeypatch.setattr(scanner, "_resolve_executable", lambda: None)
    with pytest.raises(ScannerError, match="was not found"):
        scanner.scan(target_dir)

    monkeypatch.setattr(scanner, "_resolve_executable", lambda: "semgrep")

    # 4. Timeout
    def raise_timeout(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd="semgrep", timeout=5)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    with pytest.raises(ScannerError, match="timed out"):
        scanner.scan(target_dir)

    # 5. Non-zero exit status
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=2, stdout="", stderr="invalid config"
        ),
    )
    with pytest.raises(ScannerError, match="exited with status 2: invalid config"):
        scanner.scan(target_dir)

    # 6. Malformed JSON stdout
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=0, stdout="not-json", stderr=""
        ),
    )
    with pytest.raises(ScannerError, match="malformed JSON"):
        scanner.scan(target_dir)
