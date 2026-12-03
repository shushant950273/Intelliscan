"""AST-based source code context extractor for Python and fallback windows."""

import ast
from pathlib import Path

from intelliscan.core.models import CodeContext, Finding

_TEST_DIR_NAMES = frozenset({"test", "tests", "mock", "mocks", "fixture", "fixtures"})


def is_test_file(file_path: Path) -> bool:
    """Return True if ``file_path`` looks like a test, mock, or fixture file."""
    lowered_parts = [part.lower() for part in file_path.parts]
    if any(part in _TEST_DIR_NAMES for part in lowered_parts[:-1]):
        return True

    filename = file_path.name.lower()
    stem = file_path.stem.lower()
    return (
        filename == "conftest.py"
        or filename.startswith("test_")
        or filename.endswith("_test.py")
        or "mock" in stem
        or "fixture" in stem
    )


def _extract_line_window(
    lines: list[str],
    target_line: int,
    window_lines: int,
) -> tuple[int, int, str]:
    """Extract a 1-indexed ``[start, end]`` line window around ``target_line``."""
    if not lines:
        return 1, 1, ""

    clamped = max(1, min(target_line, len(lines)))
    start_line = max(1, clamped - window_lines)
    end_line = min(len(lines), clamped + window_lines)
    snippet = "\n".join(lines[start_line - 1 : end_line])
    return start_line, end_line, snippet


def _extract_top_level_imports(tree: ast.Module, source: str) -> list[str]:
    """Collect top-level ``import`` and ``from ... import`` statements from a module."""
    imports: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            segment = ast.get_source_segment(source, node)
            imports.append(segment if segment is not None else ast.unparse(node))
    return imports


class _EnclosingFunctionFinder(ast.NodeVisitor):
    """AST visitor that finds the innermost function enclosing ``target_line``."""

    def __init__(self, target_line: int) -> None:
        self.target_line = target_line
        self.enclosing_node: ast.FunctionDef | ast.AsyncFunctionDef | None = None

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        func_start = min((d.lineno for d in node.decorator_list), default=node.lineno)
        func_end = node.end_lineno or node.lineno
        if func_start <= self.target_line <= func_end:
            self.enclosing_node = node
            # Continue visiting nested functions inside this function
            self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node)


def _extract_function_context(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    source: str,
    lines: list[str],
) -> tuple[int, int, str]:
    """Extract the line bounds and source text for a function node."""
    func_end = node.end_lineno or node.lineno
    if node.decorator_list:
        func_start = min(d.lineno for d in node.decorator_list)
        code = "\n".join(lines[func_start - 1 : func_end])
        return func_start, func_end, code

    segment = ast.get_source_segment(source, node)
    if segment is None:
        segment = "\n".join(lines[node.lineno - 1 : func_end])
    return node.lineno, func_end, segment


class AstContextExtractor:
    """Extracts enclosing Python AST functions or +-N line windows from disk."""

    def __init__(self, window_lines: int = 15) -> None:
        """Initialize the context extractor.

        Args:
            window_lines: Number of lines before and after ``finding.start_line``
                for module-level and non-Python fallback windows.
        """
        if window_lines < 0:
            raise ValueError("window_lines must be non-negative.")
        self.window_lines = window_lines

    def extract_context(self, finding: Finding, scan_root: Path) -> CodeContext:
        """Read ``scan_root / finding.file_path`` and extract structured code context."""
        target_file = Path(scan_root) / finding.file_path
        test_flag = is_test_file(finding.file_path)

        try:
            source = target_file.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return CodeContext(
                finding_id=finding.finding_id,
                context_type="MODULE_WINDOW",
                enclosing_symbol=None,
                start_line=finding.start_line,
                end_line=finding.end_line,
                context_code="",
                module_imports=[],
                is_test_file=test_flag,
                parse_error=True,
                error_message=f"Failed to read source file '{target_file}': {exc}",
            )

        lines = source.splitlines()

        if target_file.suffix.lower() != ".py":
            win_start, win_end, win_code = _extract_line_window(
                lines, finding.start_line, self.window_lines
            )
            return CodeContext(
                finding_id=finding.finding_id,
                context_type="MODULE_WINDOW",
                enclosing_symbol=None,
                start_line=win_start,
                end_line=win_end,
                context_code=win_code,
                module_imports=[],
                is_test_file=test_flag,
                parse_error=False,
            )

        try:
            tree = ast.parse(source, filename=str(target_file))
        except SyntaxError as exc:
            win_start, win_end, win_code = _extract_line_window(
                lines, finding.start_line, self.window_lines
            )
            return CodeContext(
                finding_id=finding.finding_id,
                context_type="MODULE_WINDOW",
                enclosing_symbol=None,
                start_line=win_start,
                end_line=win_end,
                context_code=win_code,
                module_imports=[],
                is_test_file=test_flag,
                parse_error=True,
                error_message=f"Python syntax error at line {exc.lineno}: {exc.msg}",
            )

        module_imports = _extract_top_level_imports(tree, source)
        finder = _EnclosingFunctionFinder(finding.start_line)
        finder.visit(tree)

        if finder.enclosing_node is not None:
            func_start, func_end, func_code = _extract_function_context(
                finder.enclosing_node, source, lines
            )
            return CodeContext(
                finding_id=finding.finding_id,
                context_type="FUNCTION",
                enclosing_symbol=finder.enclosing_node.name,
                start_line=func_start,
                end_line=func_end,
                context_code=func_code,
                module_imports=module_imports,
                is_test_file=test_flag,
                parse_error=False,
            )

        win_start, win_end, win_code = _extract_line_window(
            lines, finding.start_line, self.window_lines
        )
        return CodeContext(
            finding_id=finding.finding_id,
            context_type="MODULE_WINDOW",
            enclosing_symbol=None,
            start_line=win_start,
            end_line=win_end,
            context_code=win_code,
            module_imports=module_imports,
            is_test_file=test_flag,
            parse_error=False,
        )
