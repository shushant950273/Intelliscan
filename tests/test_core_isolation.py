"""Static architecture test enforcing core isolation from UI layers (NFR-05 / ADR 0001)."""

import ast
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent / "src" / "intelliscan" / "core"
FORBIDDEN_PREFIXES = (
    "intelliscan.cli",
    "intelliscan.dashboard",
    "cli",
    "dashboard",
    "typer",
    "streamlit",
)


def _is_forbidden_module(module_name: str) -> bool:
    return any(
        module_name == prefix or module_name.startswith(f"{prefix}.")
        for prefix in FORBIDDEN_PREFIXES
    )


def test_core_has_no_ui_or_presentation_imports() -> None:
    """Verify no module inside src/intelliscan/core/ imports cli, dashboard, typer, or streamlit."""
    py_files = sorted(CORE_DIR.rglob("*.py"))
    assert py_files, "Expected Python files inside src/intelliscan/core/"

    violations: list[str] = []
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if _is_forbidden_module(alias.name):
                        violations.append(
                            f"{py_file.name}:{node.lineno} imports '{alias.name}'"
                        )
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and _is_forbidden_module(node.module)
            ):
                violations.append(
                    f"{py_file.name}:{node.lineno} imports from '{node.module}'"
                )

    assert not violations, f"Core-UI isolation violated: {violations}"
