import json

import click
import pytest
from conftest import InvokeCli

from donelog.export import ExportFormat, render
from donelog.formatting import (
    TITLE_COLUMN_WIDTH,
    display_width,
    fit_to_width,
    format_counts,
    format_task_detail,
    format_task_line,
    printable,
)
from donelog.models import Source, Status, Task

ANSI_START = "\x1b["


def test_printable_removes_terminal_control_sequences() -> None:
    assert printable("a\x1b[2Jb\x1b]0;evil title\x07c\x1b[31md\x00e") == "abcde"
    assert printable("line one\nline two\tend") == "line one line two end"
    assert printable("line one\nline two", multiline=True) == "line one\nline two"
    assert printable("ログイン\x7f機能\x9b") == "ログイン機能"


def test_task_text_from_an_agent_cannot_control_the_terminal() -> None:
    task = make_task(
        title="Login\x1b]0;pwned\x07",
        summary="- ok\x1b[2J\n- next",
        files=("src/\x1b[8mhidden.py",),
        check_note="note\x1b[1A",
        checked_at="2026-12-01T02:00:00+00:00",
    )

    for text in (format_task_line(task), format_task_detail(task)):
        assert "\x1b" not in text
        assert "\x07" not in text
    assert "- ok\n- next" in format_task_detail(task)


@pytest.fixture(autouse=True)
def plain_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Compare plain text here; the color tests below turn colors back on."""
    monkeypatch.setenv("NO_COLOR", "1")


def make_task(**overrides: object) -> Task:
    fields: dict[str, object] = {
        "id": 3,
        "title": "ログイン機能",
        "summary": "- 認証を追加\n- テストを追加",
        "status": Status.DONE,
        "source": Source.AI,
        "agent": "claude-code",
        "files": ("src/auth.py",),
        "tags": ("auth",),
        "created_at": "2026-12-01T00:00:00+00:00",
        "updated_at": "2026-12-01T01:30:00+00:00",
        "completed_at": "2026-12-01T01:30:00+00:00",
    }
    fields.update(overrides)
    return Task(**fields)  # type: ignore[arg-type]


def test_display_width_counts_japanese_as_two_columns() -> None:
    assert display_width("abc") == 3
    assert display_width("認証") == 4


def test_fit_to_width_pads_and_truncates_by_columns() -> None:
    assert fit_to_width("ab", 4) == "ab  "
    assert fit_to_width("認証機能", 6) == "認証… "
    assert display_width(fit_to_width("認証機能", 6)) == 6


def test_task_line_columns_line_up_for_japanese_and_english() -> None:
    japanese = format_task_line(make_task(title="認証" * 30))
    english = format_task_line(make_task(title="Login"))

    assert japanese.startswith("T-0003  done")
    assert display_width(japanese) == display_width(english)
    assert japanese[-16:] == english[-16:]  # same updated time, same position
    assert TITLE_COLUMN_WIDTH == 40


def test_task_detail_lists_every_field() -> None:
    detail = format_task_detail(make_task())

    for expected in ["T-0003", "ログイン機能", "done", "ai (claude-code)", "src/auth.py", "auth"]:
        assert expected in detail
    assert "- 認証を追加" in detail


def test_status_is_colored_unless_no_color_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    assert ANSI_START not in format_task_line(make_task())

    monkeypatch.delenv("NO_COLOR")
    colored = format_task_line(make_task())
    assert ANSI_START in colored
    assert click.unstyle(colored) == format_task_line_plain(make_task())


def format_task_line_plain(task: Task) -> str:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("NO_COLOR", "1")
        return format_task_line(task)


def test_cli_output_has_no_colors_when_it_is_not_a_terminal(
    initialized: object, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NO_COLOR")
    assert cli("add", "Piped").exit_code == 0
    result = cli("list")
    assert "Piped" in result.output
    assert ANSI_START not in result.output


def test_counts_line_lists_every_status_in_sidebar_order() -> None:
    counts = {Status.DONE: 2, Status.TODO: 1}
    assert format_counts(counts) == "3 tasks: 0 in_progress, 1 todo, 2 done"
    assert format_counts({Status.TODO: 1}) == "1 task: 0 in_progress, 1 todo, 0 done"


def test_markdown_export_is_stable_and_uses_utc() -> None:
    tasks = [make_task(), make_task(id=4, title="Docs", files=(), tags=(), completed_at=None)]

    first = render(tasks, ExportFormat.MD)
    second = render(tasks, ExportFormat.MD)

    assert first == second
    assert first.startswith("# Task log\n\n2 tasks\n")
    assert "## T-0003 ログイン機能" in first
    assert "- Completed: 2026-12-01 01:30 UTC" in first
    assert "- Files: `src/auth.py`" in first
    assert "## T-0004 Docs" in first


def test_json_export_keeps_japanese_readable() -> None:
    text = render([make_task()], ExportFormat.JSON)

    assert "ログイン機能" in text
    data = json.loads(text)
    assert data["tasks"][0]["display_id"] == "T-0003"
    assert data["tasks"][0]["files"] == ["src/auth.py"]
