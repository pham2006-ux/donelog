"""Turn tasks into text for the terminal."""

import os
import re
import unicodedata
from collections.abc import Mapping
from datetime import datetime

import typer

from donelog.models import Status, Task

TITLE_COLUMN_WIDTH = 40
_STATUS_COLUMN_WIDTH = max(len(status.value) for status in Status)
_ELLIPSIS = "…"

# The same colors as the VS Code sidebar. typer.echo drops them when the output
# is not a terminal (a pipe or a file), and NO_COLOR turns them off.
STATUS_COLORS: Mapping[Status, str] = {
    Status.IN_PROGRESS: "blue",
    Status.TODO: "yellow",
    Status.DONE: "green",
}
STATUS_ORDER = (Status.IN_PROGRESS, Status.TODO, Status.DONE)


# Task text is written by AI agents. Terminal control sequences in it could move
# the cursor, hide text or change the window title, so they are removed first.
_ESCAPE_SEQUENCE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b.?")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_LINE_BREAKS = re.compile(r"[\t\n]")


def printable(text: str, *, multiline: bool = False) -> str:
    """`text` without terminal control characters. Single-line text also loses tabs and newlines."""
    cleaned = _CONTROL_CHARS.sub("", _ESCAPE_SEQUENCE.sub("", text))
    return cleaned if multiline else _LINE_BREAKS.sub(" ", cleaned)


def use_color() -> bool:
    """False when the NO_COLOR environment variable is set (https://no-color.org)."""
    return not os.environ.get("NO_COLOR")


def styled_status(status: Status, width: int = 0) -> str:
    text = status.value.ljust(width)
    return typer.style(text, fg=STATUS_COLORS[status]) if use_color() else text


def char_width(char: str) -> int:
    """Return how many terminal columns one character uses (CJK characters use 2)."""
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def display_width(text: str) -> int:
    return sum(char_width(char) for char in text)


def fit_to_width(text: str, width: int) -> str:
    """Cut `text` to `width` columns (adding "…" if cut), then pad with spaces."""
    if display_width(text) > width:
        kept: list[str] = []
        used = 0
        for char in text:
            if used + char_width(char) > width - 1:
                break
            kept.append(char)
            used += char_width(char)
        text = "".join(kept) + _ELLIPSIS
    return text + " " * (width - display_width(text))


def format_local_time(iso_text: str | None) -> str:
    """Show an ISO 8601 UTC time as local "YYYY-MM-DD HH:MM"."""
    if not iso_text:
        return "-"
    return datetime.fromisoformat(iso_text).astimezone().strftime("%Y-%m-%d %H:%M")


def format_task_line(task: Task) -> str:
    """One line for list/search: ID, status, title, updated time."""
    title = fit_to_width(printable(task.title), TITLE_COLUMN_WIDTH)
    status = styled_status(task.status, _STATUS_COLUMN_WIDTH)
    return f"{task.display_id}  {status}  {title}  {format_local_time(task.updated_at)}"


def format_counts(counts: Mapping[Status, int]) -> str:
    """The last line of `donelog list`, e.g. "5 tasks: 1 in_progress, 2 todo, 2 done"."""
    total = sum(counts.values())
    noun = "task" if total == 1 else "tasks"
    parts = [f"{counts.get(status, 0)} {styled_status(status)}" for status in STATUS_ORDER]
    return f"{total} {noun}: {', '.join(parts)}"


def format_task_detail(task: Task) -> str:
    """Several lines for `donelog show`."""
    source = task.source.value + (f" ({printable(task.agent)})" if task.agent else "")
    files = printable(", ".join(task.files)) if task.files else "-"
    tags = printable(", ".join(task.tags)) if task.tags else "-"
    lines = [
        f"{task.display_id}  {printable(task.title)}",
        "",
        f"Status:     {styled_status(task.status)}",
        f"Source:     {source}",
        f"Created:    {format_local_time(task.created_at)}",
        f"Updated:    {format_local_time(task.updated_at)}",
        f"Completed:  {format_local_time(task.completed_at)}",
        f"Verified:   {format_local_time(task.verified_at)}",
        f"Files:      {files}",
        f"Tags:       {tags}",
        "",
        "Summary:",
        printable(task.summary, multiline=True) if task.summary else "-",
    ]
    if task.check_note and task.checked_at:
        note = printable(task.check_note, multiline=True)
        lines += ["", f"Check note ({format_local_time(task.checked_at)}):", note]
    return "\n".join(lines)
