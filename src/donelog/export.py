"""Write all tasks out as Markdown or JSON.

The output has no "exported at" time, so exporting twice without changes gives
the same file. That keeps diffs clean when the file is committed.
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from enum import StrEnum

from donelog.models import Task
from donelog.store import SCHEMA_VERSION


class ExportFormat(StrEnum):
    MD = "md"
    JSON = "json"


def task_to_dict(task: Task) -> dict[str, object]:
    return {
        "id": task.id,
        "display_id": task.display_id,
        "title": task.title,
        "summary": task.summary,
        "status": task.status.value,
        "source": task.source.value,
        "agent": task.agent,
        "files": list(task.files),
        "tags": list(task.tags),
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "completed_at": task.completed_at,
    }


def to_json(tasks: Sequence[Task]) -> str:
    document = {
        "schema_version": SCHEMA_VERSION,
        "tasks": [task_to_dict(task) for task in tasks],
    }
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def _format_utc(iso_text: str) -> str:
    return datetime.fromisoformat(iso_text).astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _markdown_section(task: Task) -> str:
    source = task.source.value + (f" ({task.agent})" if task.agent else "")
    lines = [
        f"## {task.display_id} {task.title}",
        "",
        f"- Status: {task.status.value}",
        f"- Source: {source}",
        f"- Created: {_format_utc(task.created_at)}",
        f"- Updated: {_format_utc(task.updated_at)}",
    ]
    if task.completed_at:
        lines.append(f"- Completed: {_format_utc(task.completed_at)}")
    if task.files:
        lines.append("- Files: " + ", ".join(f"`{path}`" for path in task.files))
    if task.tags:
        lines.append("- Tags: " + ", ".join(task.tags))
    if task.summary:
        lines.extend(["", task.summary])
    return "\n".join(lines)


def to_markdown(tasks: Sequence[Task]) -> str:
    header = f"# Task log\n\n{len(tasks)} task{'s' if len(tasks) != 1 else ''}"
    sections = [_markdown_section(task) for task in tasks]
    return "\n\n".join([header, *sections]) + "\n"


def render(tasks: Sequence[Task], export_format: ExportFormat) -> str:
    if export_format is ExportFormat.JSON:
        return to_json(tasks)
    return to_markdown(tasks)
