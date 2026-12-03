"""Read the input of `donelog restore`, which editors use for Undo and Redo.

The input is JSON from another program, so every field is checked before
anything is written:

    {"changes": [{"id": 3, "expected": TASK or null, "task": TASK or null}]}

TASK has the shape that `--json` prints (see `export.task_to_dict`).
"""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from donelog.models import MAX_TASK_ID, TITLE_MAX_LENGTH, Source, Status, Task
from donelog.store import Restore

# Enough for undoing "select all, delete" in a large task log.
MAX_CHANGES = 10_000
# The input is read into memory, so it has a limit too (about 3 KB per task).
MAX_INPUT_BYTES = 64 * 1024 * 1024


class RestoreInputError(ValueError):
    """The input of `donelog restore` is not what it should be."""


def _text(data: Mapping[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise RestoreInputError(f'"{key}" must be text.')
    try:
        # JSON may hold half of a character pair ("\ud800"), which SQLite cannot store.
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise RestoreInputError(f'"{key}" has a broken character.') from error
    return value


def _optional_time(data: Mapping[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    return _time(data, key)


def _time(data: Mapping[str, Any], key: str) -> str:
    value = _text(data, key)
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as error:
        raise RestoreInputError(f'"{key}" is not a date and time: {value}') from error
    # Only the form the store writes, such as 2026-12-03T01:02:03+00:00: tasks are
    # sorted by comparing this text, so another form would sort in the wrong place.
    if moment.tzinfo is None or moment.astimezone(UTC).isoformat(timespec="seconds") != value:
        raise RestoreInputError(f'"{key}" must look like 2026-12-03T01:02:03+00:00: {value}')
    return value


def _texts(data: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = data.get(key)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise RestoreInputError(f'"{key}" must be a list of text.')
    return tuple(value)


def _task_id(value: object) -> int:
    # bool is a kind of int in Python, but true/false is not an ID.
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= MAX_TASK_ID:
        raise RestoreInputError(f"{value!r} is not a task ID.")
    return value


def task_from_dict(data: object) -> Task:
    """A task from the JSON that `--json` prints. Raises RestoreInputError."""
    if not isinstance(data, dict):
        raise RestoreInputError("A task must be a JSON object.")
    title = _text(data, "title")
    if not title.strip() or len(title) > TITLE_MAX_LENGTH:
        raise RestoreInputError(f"The title must have 1 to {TITLE_MAX_LENGTH} characters.")
    agent = data.get("agent")
    if agent is not None and not isinstance(agent, str):
        raise RestoreInputError('"agent" must be text or null.')
    try:
        status = Status(_text(data, "status"))
        source = Source(_text(data, "source"))
    except ValueError as error:
        raise RestoreInputError(str(error)) from error
    return Task(
        id=_task_id(data.get("id")),
        title=title,
        summary=_text(data, "summary"),
        status=status,
        source=source,
        agent=agent,
        files=_texts(data, "files"),
        tags=_texts(data, "tags"),
        created_at=_time(data, "created_at"),
        updated_at=_time(data, "updated_at"),
        completed_at=_optional_time(data, "completed_at"),
        verified_at=_optional_time(data, "verified_at"),
        checked_at=_optional_time(data, "checked_at"),
        check_note=_text(data, "check_note"),
    )


def _optional_task(data: Mapping[str, Any], key: str, task_id: int) -> Task | None:
    value = data.get(key, None)
    if value is None:
        return None
    task = task_from_dict(value)
    if task.id != task_id:
        raise RestoreInputError(f'"{key}" is task {task.id}, not task {task_id}.')
    return task


def parse_restore_input(text: str) -> list[Restore]:
    """The changes to put back. Raises RestoreInputError."""
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        raise RestoreInputError(f"The input is not JSON: {error}") from error
    except RecursionError as error:  # lists inside lists, thousands deep
        raise RestoreInputError("The input is nested too deeply.") from error
    changes = document.get("changes") if isinstance(document, dict) else None
    if not isinstance(changes, list) or not changes:
        raise RestoreInputError('The input needs a non-empty "changes" list.')
    if len(changes) > MAX_CHANGES:
        raise RestoreInputError(f"Put back {MAX_CHANGES} tasks or fewer at a time.")
    items: list[Restore] = []
    seen: set[int] = set()
    for change in changes:
        if not isinstance(change, dict):
            raise RestoreInputError("Each change must be a JSON object.")
        task_id = _task_id(change.get("id"))
        if task_id in seen:
            raise RestoreInputError(f"Task {task_id} is given twice.")
        seen.add(task_id)
        expected = _optional_task(change, "expected", task_id)
        target = _optional_task(change, "task", task_id)
        items.append(Restore(task_id, expected, target))
    return items
