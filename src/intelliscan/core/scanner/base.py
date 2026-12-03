"""Abstract SAST scanner interface and shared scanner exception."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path

from intelliscan.core.models import Finding


class ScannerError(RuntimeError):
    """Raised when a SAST scanner fails to execute or produce valid output."""


class SastScanner(ABC):
    """Abstract interface for static application security testing (SAST) scanners."""

    @abstractmethod
    def scan(
        self,
        target_path: Path,
        rule_packs: Sequence[str] | None = None,
    ) -> list[Finding]:
        """Execute a static analysis scan over ``target_path`` and return findings."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the underlying scanner binary is installed and executable."""
