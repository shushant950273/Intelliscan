"""Semgrep CLI implementation of the SastScanner interface."""

import json
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from intelliscan.core.models import Finding
from intelliscan.core.scanner.base import SastScanner, ScannerError
from intelliscan.core.scanner.semgrep_parser import (
    SemgrepParseError,
    parse_semgrep_output,
)

DEFAULT_RULE_PACKS: tuple[str, ...] = (
    "p/python",
    "p/security-audit",
    "p/secrets",
)


class SemgrepScanner(SastScanner):
    """SAST scanner adapter that invokes the local Semgrep CLI in JSON mode."""

    def __init__(
        self,
        executable: str = "semgrep",
        default_rule_packs: Sequence[str] = DEFAULT_RULE_PACKS,
        timeout_seconds: int = 300,
    ) -> None:
        """Initialize the Semgrep CLI wrapper.

        Args:
            executable: Binary name or explicit path to the Semgrep executable.
            default_rule_packs: Rule packs used when ``scan()`` omits ``rule_packs``.
            timeout_seconds: Maximum seconds to wait for the Semgrep process.
        """
        self.executable = executable
        self.default_rule_packs = tuple(default_rule_packs)
        self.timeout_seconds = timeout_seconds

    def _resolve_executable(self) -> str | None:
        """Locate the Semgrep executable on PATH or inside the active Python Scripts dir."""
        found = shutil.which(self.executable)
        if found:
            return found

        candidate_path = Path(self.executable)
        if len(candidate_path.parts) > 1:
            return str(candidate_path) if candidate_path.is_file() else None

        scripts_dir = Path(sys.executable).resolve().parent
        for name in (self.executable, f"{self.executable}.exe"):
            local_bin = scripts_dir / name
            if local_bin.is_file():
                return str(local_bin)

        return None

    def is_available(self) -> bool:
        """Check whether Semgrep is installed and responds to ``--version``."""
        exe = self._resolve_executable()
        if exe is None:
            return False

        try:
            completed = subprocess.run(
                [exe, "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=False,
                shell=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False

        return completed.returncode == 0

    def build_command(
        self,
        executable: str,
        target_path: Path,
        rule_packs: Sequence[str],
    ) -> list[str]:
        """Build the Semgrep CLI argument vector without shell interpolation."""
        cmd: list[str] = [executable, "scan"]
        for pack in rule_packs:
            cmd.extend(["--config", pack])
        cmd.extend(["--json", str(target_path)])
        return cmd

    def scan(
        self,
        target_path: Path,
        rule_packs: Sequence[str] | None = None,
    ) -> list[Finding]:
        """Run Semgrep CLI over ``target_path`` and return normalized findings."""
        target = Path(target_path)
        if not target.exists():
            raise ScannerError(f"Scan target path does not exist: '{target}'")

        packs = (
            list(rule_packs)
            if rule_packs is not None
            else list(self.default_rule_packs)
        )
        if not packs:
            raise ScannerError("At least one Semgrep rule pack must be specified.")

        exe = self._resolve_executable()
        if exe is None:
            raise ScannerError(
                f"Semgrep executable '{self.executable}' was not found on PATH "
                "or in the active Python environment."
            )

        cmd = self.build_command(exe, target, packs)

        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ScannerError(
                f"Semgrep scan timed out after {self.timeout_seconds}s on '{target}'."
            ) from exc
        except OSError as exc:
            raise ScannerError(f"Failed to execute Semgrep CLI '{exe}': {exc}") from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise ScannerError(
                f"Semgrep exited with status {completed.returncode}: {detail}"
            )

        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise ScannerError(
                f"Semgrep produced malformed JSON output: {exc}"
            ) from exc

        try:
            return parse_semgrep_output(payload, scan_root=target)
        except SemgrepParseError as exc:
            raise ScannerError(f"Failed to parse Semgrep output: {exc}") from exc
