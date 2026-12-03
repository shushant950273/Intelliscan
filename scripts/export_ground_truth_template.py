"""Generate a blind ground-truth labeling template from PyGoat Semgrep findings."""

import argparse
import json
from pathlib import Path
from typing import Any

from intelliscan.core.scanner import parse_semgrep_output

DEFAULT_INPUT = Path("results") / "pygoat_3packs.json"
DEFAULT_OUTPUT = Path("tests") / "data" / "ground_truth.json"
DEFAULT_SCAN_ROOT = "C:/dev/targets/pygoat"


def build_ground_truth_template(
    semgrep_json_path: Path = DEFAULT_INPUT,
    scan_root: str = DEFAULT_SCAN_ROOT,
    labeler_id: str = "owner",
) -> dict[str, list[dict[str, Any]]]:
    """Parse Semgrep findings and return a sorted GroundTruthManifest template dict."""
    findings = parse_semgrep_output(semgrep_json_path, scan_root=scan_root)
    sorted_findings = sorted(
        findings,
        key=lambda f: (f.file_path.as_posix(), f.start_line, f.rule_id),
    )

    entries: list[dict[str, Any]] = [
        {
            "finding_id": finding.finding_id,
            "rule_id": finding.rule_id,
            "file_path": finding.file_path.as_posix(),
            "line_number": finding.start_line,
            "ground_truth": "",
            "justification": "",
            "labeling_date": None,
            "labeler_id": labeler_id,
        }
        for finding in sorted_findings
    ]
    return {"entries": entries}


def export_template(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    scan_root: str = DEFAULT_SCAN_ROOT,
    *,
    overwrite: bool = False,
) -> int:
    """Write the sorted blind labeling template JSON to ``output_path``."""
    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"Refusing to overwrite existing ground-truth file '{output_path}'. "
            "Pass --overwrite to regenerate."
        )

    manifest = build_ground_truth_template(input_path, scan_root=scan_root)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return len(manifest["entries"])


def main() -> None:
    """CLI entry point for generating the blind ground-truth template."""
    parser = argparse.ArgumentParser(
        description="Export a blind GroundTruthManifest template from Semgrep JSON."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--scan-root", type=str, default=DEFAULT_SCAN_ROOT)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    count = export_template(
        input_path=args.input,
        output_path=args.output,
        scan_root=args.scan_root,
        overwrite=args.overwrite,
    )
    print(f"Exported {count} ground-truth template entries to {args.output}")


if __name__ == "__main__":
    main()
