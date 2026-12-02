"""Turn tasks into text for the terminal."""

import unicodedata
from datetime import datetime

from donelog.models import Status, Task

TITLE_COLUMN_WIDTH = 40
_STATUS_COLUMN_WIDTH = max(len(status.value) for status in Status)
_ELLIPSIS = "…"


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
    title = fit_to_width(task.title, TITLE_COLUMN_WIDTH)
    status = task.status.value.ljust(_STATUS_COLUMN_WIDTH)
    return f"{task.display_id}  {status}  {title}  {format_local_time(task.updated_at)}"


def format_task_detail(task: Task) -> str:
    """Several lines for `donelog show`."""
    source = task.source.value + (f" ({task.agent})" if task.agent else "")
    lines = [
        f"{task.display_id}  {task.title}",
        "",
        f"Status:     {task.status.value}",
        f"Source:     {source}",
        f"Created:    {format_local_time(task.created_at)}",
        f"Updated:    {format_local_time(task.updated_at)}",
        f"Completed:  {format_local_time(task.completed_at)}",
        f"Verified:   {format_local_time(task.verified_at)}",
        f"Files:      {', '.join(task.files) if task.files else '-'}",
        f"Tags:       {', '.join(task.tags) if task.tags else '-'}",
        "",
        "Summary:",
        task.summary if task.summary else "-",
    ]
    if task.check_note and task.checked_at:
        lines += ["", f"Check note ({format_local_time(task.checked_at)}):", task.check_note]
    return "\n".join(lines)
