"""Parser for Semgrep JSON output into IntelliScan Finding models."""

import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any

from intelliscan.core.models import Finding


class SemgrepParseError(ValueError):
    """Raised when Semgrep output cannot be read or does not match expected JSON schema."""


def compute_finding_id(relative_path: str, rule_id: str, start_line: int) -> str:
    """Compute a deterministic SHA-256 identifier for a finding.

    The ID is computed as the hexadecimal SHA-256 digest of the UTF-8 string
    ``"{relative_path}:{rule_id}:{start_line}"``, where ``relative_path`` uses
    forward slashes relative to the scan root. Because it depends only on the
    normalized path, rule ID, and 1-indexed start line, the same alert receives
    the exact same ID across repeated scans and platforms.
    """
    payload = f"{relative_path}:{rule_id}:{start_line}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize_finding_path(
    raw_path: str,
    scan_root: Path | str | None = None,
) -> Path:
    """Normalize a Semgrep finding path to a relative Path using forward slashes.

    Converts Windows backslashes to forward slashes and, when ``scan_root`` is
    provided, strips the scan root prefix so the returned path is relative to
    ``scan_root``.
    """
    posix_path = raw_path.replace("\\", "/").strip()

    if scan_root is not None:
        root_posix = str(scan_root).replace("\\", "/").rstrip("/")
        if root_posix:
            try:
                posix_path = PurePosixPath(posix_path).relative_to(PurePosixPath(root_posix)).as_posix()
            except ValueError:
                # Handle Windows drive-letter casing differences (e.g. C:/ vs c:/)
                if posix_path.lower().startswith(root_posix.lower() + "/"):
                    posix_path = posix_path[len(root_posix) + 1 :]

    while posix_path.startswith("./"):
        posix_path = posix_path[2:]

    return Path(posix_path)


def _load_semgrep_dict(source: Path | str | dict[str, Any]) -> dict[str, Any]:
    """Load and validate the top-level Semgrep JSON object from a path or dict."""
    if isinstance(source, dict):
        data = source
    elif isinstance(source, (Path, str)):
        path = Path(source)
        try:
            raw_text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SemgrepParseError(f"Failed to read Semgrep JSON file '{path}': {exc}") from exc

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise SemgrepParseError(f"Malformed JSON in Semgrep output '{path}': {exc}") from exc
    else:
        raise SemgrepParseError(
            f"Unsupported Semgrep output source type: {type(source).__name__}"
        )

    if not isinstance(data, dict):
        raise SemgrepParseError("Semgrep JSON root must be a JSON object.")

    if "results" not in data or not isinstance(data["results"], list):
        raise SemgrepParseError("Non-Semgrep JSON: missing or invalid 'results' list.")

    return data


def _parse_single_finding(
    item: Any,
    index: int,
    scan_root: Path | str | None,
) -> Finding:
    """Parse a single Semgrep result dictionary into a Finding model."""
    if not isinstance(item, dict):
        raise SemgrepParseError(f"Finding at index {index} must be a JSON object.")

    rule_id = item.get("check_id")
    raw_path = item.get("path")
    start = item.get("start")
    end = item.get("end")
    extra = item.get("extra")

    if not isinstance(rule_id, str) or not rule_id:
        raise SemgrepParseError(f"Finding at index {index} is missing a valid 'check_id'.")
    if not isinstance(raw_path, str) or not raw_path:
        raise SemgrepParseError(f"Finding at index {index} is missing a valid 'path'.")
    if not isinstance(start, dict) or not isinstance(end, dict):
        raise SemgrepParseError(f"Finding at index {index} is missing 'start' or 'end' coordinates.")
    if not isinstance(extra, dict):
        raise SemgrepParseError(f"Finding at index {index} is missing 'extra' object.")

    start_line = start.get("line")
    end_line = end.get("line")
    if not isinstance(start_line, int) or not isinstance(end_line, int):
        raise SemgrepParseError(f"Finding at index {index} is missing integer line numbers.")

    start_col = start.get("col", 1)
    end_col = end.get("col", 1)
    if not isinstance(start_col, int) or not isinstance(end_col, int):
        raise SemgrepParseError(f"Finding at index {index} has non-integer column numbers.")

    message = extra.get("message")
    if not isinstance(message, str):
        raise SemgrepParseError(f"Finding at index {index} is missing 'extra.message'.")

    severity = extra.get("severity") or "WARNING"
    raw_snippet = extra.get("lines") or ""
    metadata = extra.get("metadata")
    if metadata is None:
        metadata = {}
    elif not isinstance(metadata, dict):
        raise SemgrepParseError(f"Finding at index {index} has non-dict 'extra.metadata'.")

    file_path = normalize_finding_path(raw_path, scan_root=scan_root)
    finding_id = compute_finding_id(file_path.as_posix(), rule_id, start_line)

    return Finding(
        finding_id=finding_id,
        rule_id=rule_id,
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        start_col=start_col,
        end_col=end_col,
        message=message,
        severity=str(severity),
        raw_snippet=str(raw_snippet),
        metadata=metadata,
    )


def parse_semgrep_output(
    source: Path | str | dict[str, Any],
    scan_root: Path | str | None = None,
) -> list[Finding]:
    """Parse Semgrep JSON output (a file path or loaded dict) into Finding models.

    Args:
        source: Path to a Semgrep JSON file or an already-parsed Semgrep dict.
        scan_root: Optional root directory used to normalize finding paths to
            relative paths with forward slashes.

    Returns:
        List of normalized ``Finding`` objects (empty list if ``results`` is empty).

    Raises:
        SemgrepParseError: If the input cannot be read, contains invalid JSON,
            or does not conform to the Semgrep JSON structure.
    """
    data = _load_semgrep_dict(source)
    return [
        _parse_single_finding(item, index=idx, scan_root=scan_root)
        for idx, item in enumerate(data["results"])
    ]

