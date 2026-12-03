"""Unit tests for AstContextExtractor and test-file heuristics."""

from pathlib import Path
from textwrap import dedent

import pytest

from intelliscan.core.context import AstContextExtractor, is_test_file
from intelliscan.core.models import Finding


def _make_finding(
    rel_path: str,
    start_line: int,
    end_line: int | None = None,
    raw_snippet: str = "requires login",
) -> Finding:
    return Finding(
        finding_id="f-test-1",
        rule_id="python.lang.security.audit.test-rule",
        file_path=Path(rel_path),
        start_line=start_line,
        end_line=end_line if end_line is not None else start_line,
        start_col=1,
        end_col=10,
        message="Sample finding",
        severity="WARNING",
        raw_snippet=raw_snippet,
    )


def test_extracts_top_level_imports_and_nested_function(tmp_path: Path) -> None:
    """Innermost nested function is selected along with top-level imports."""
    src = tmp_path / "app" / "service.py"
    src.parent.mkdir(parents=True)
    src.write_text(
        dedent(
            """\
            import os
            from pathlib import Path

            def outer(user_input: str) -> str:
                import json
                def inner(val: str) -> str:
                    return eval(val)
                return inner(user_input)
            """
        ),
        encoding="utf-8",
    )

    finding = _make_finding("app/service.py", start_line=7)
    ctx = AstContextExtractor().extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "FUNCTION"
    assert ctx.enclosing_symbol == "inner"
    assert ctx.start_line == 6
    assert ctx.end_line == 7
    assert "def inner(val: str) -> str:" in ctx.context_code
    assert "return eval(val)" in ctx.context_code
    assert "requires login" not in ctx.context_code
    # Only top-level module imports (not function-scoped 'import json')
    assert ctx.module_imports == ["import os", "from pathlib import Path"]
    assert ctx.is_test_file is False
    assert ctx.parse_error is False


def test_extracts_async_function(tmp_path: Path) -> None:
    """Async functions are extracted via AsyncFunctionDef."""
    src = tmp_path / "api.py"
    src.write_text(
        dedent(
            """\
            import asyncio

            async def fetch_data(cmd: str) -> None:
                await asyncio.sleep(0)
                eval(cmd)
            """
        ),
        encoding="utf-8",
    )

    finding = _make_finding("api.py", start_line=5)
    ctx = AstContextExtractor().extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "FUNCTION"
    assert ctx.enclosing_symbol == "fetch_data"
    assert ctx.start_line == 3
    assert ctx.end_line == 5
    assert "async def fetch_data" in ctx.context_code
    assert ctx.module_imports == ["import asyncio"]
    assert ctx.parse_error is False


def test_extracts_decorated_function_when_alert_is_on_decorator(tmp_path: Path) -> None:
    """Alerts reported on a decorator line (e.g. @csrf_exempt) include the decorated function."""
    src = tmp_path / "views.py"
    src.write_text(
        dedent(
            """\
            from django.views.decorators.csrf import csrf_exempt

            @csrf_exempt
            def update_profile(request):
                return request.POST.get('name')
            """
        ),
        encoding="utf-8",
    )

    finding = _make_finding("views.py", start_line=3, end_line=5)
    ctx = AstContextExtractor().extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "FUNCTION"
    assert ctx.enclosing_symbol == "update_profile"
    assert ctx.start_line == 3
    assert ctx.end_line == 5
    assert ctx.context_code.startswith("@csrf_exempt")
    assert "def update_profile(request):" in ctx.context_code


def test_module_level_window_fallback(tmp_path: Path) -> None:
    """Alerts outside any function extract a +-15 line MODULE_WINDOW plus imports."""
    lines = ["import os", "import sys"]
    lines.extend([f"VAR_{i} = {i}" for i in range(1, 40)])
    src = tmp_path / "config.py"
    src.write_text("\n".join(lines), encoding="utf-8")

    # Line 22 is VAR_20; +-15 window -> lines 7 to 37
    finding = _make_finding("config.py", start_line=22)
    ctx = AstContextExtractor(window_lines=15).extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "MODULE_WINDOW"
    assert ctx.enclosing_symbol is None
    assert ctx.start_line == 7
    assert ctx.end_line == 37
    assert "VAR_20 = 20" in ctx.context_code
    assert ctx.module_imports == ["import os", "import sys"]
    assert ctx.parse_error is False


def test_non_python_html_template_window(tmp_path: Path) -> None:
    """Non-Python files like .html templates extract a +-15 line window with parse_error=False."""
    tpl = tmp_path / "challenge" / "templates" / "challenge.html"
    tpl.parent.mkdir(parents=True)
    html_lines = [f"<p>Line {i}</p>" for i in range(1, 35)]
    html_lines[20] = "<div>{{ user_bio | safe }}</div>"
    tpl.write_text("\n".join(html_lines), encoding="utf-8")

    finding = _make_finding("challenge/templates/challenge.html", start_line=21)
    ctx = AstContextExtractor(window_lines=15).extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "MODULE_WINDOW"
    assert ctx.enclosing_symbol is None
    assert ctx.start_line == 6
    assert ctx.end_line == 34
    assert "{{ user_bio | safe }}" in ctx.context_code
    assert ctx.module_imports == []
    assert ctx.parse_error is False


def test_python_syntax_error_sets_parse_error_with_raw_window(tmp_path: Path) -> None:
    """Malformed .py files do not crash; extract raw window and set parse_error=True."""
    bad_py = tmp_path / "broken.py"
    bad_py.write_text(
        dedent(
            """\
            def broken_func(
                x = eval(user_input)
                return x
            """
        ),
        encoding="utf-8",
    )

    finding = _make_finding("broken.py", start_line=2)
    ctx = AstContextExtractor().extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "MODULE_WINDOW"
    assert ctx.enclosing_symbol is None
    assert "x = eval(user_input)" in ctx.context_code
    assert ctx.parse_error is True
    assert ctx.error_message is not None
    assert "syntax error" in ctx.error_message.lower()


def test_missing_file_sets_parse_error_gracefully(tmp_path: Path) -> None:
    """Unreadable or missing source files set parse_error=True without crashing."""
    finding = _make_finding("missing/app.py", start_line=10)
    ctx = AstContextExtractor().extract_context(finding, scan_root=tmp_path)

    assert ctx.context_type == "MODULE_WINDOW"
    assert ctx.context_code == ""
    assert ctx.parse_error is True
    assert ctx.error_message is not None
    assert "Failed to read" in ctx.error_message


@pytest.mark.parametrize(
    ("rel_path", "expected"),
    [
        ("app/views.py", False),
        ("challenge/templates/login.html", False),
        ("tests/test_auth.py", True),
        ("app/test_views.py", True),
        ("app/views_test.py", True),
        ("app/fixtures/dummy_creds.py", True),
        ("app/mock_client.py", True),
        ("conftest.py", True),
    ],
)
def test_is_test_file_heuristics(rel_path: str, expected: bool) -> None:
    """Test-file detection identifies tests, mocks, and fixtures accurately."""
    assert is_test_file(Path(rel_path)) is expected
