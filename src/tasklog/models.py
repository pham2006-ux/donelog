"""Core data types for tasklog."""

import re
from dataclasses import dataclass
from enum import StrEnum

TITLE_MAX_LENGTH = 60
MAX_TASK_ID = 2**63 - 1  # largest INTEGER that SQLite can store
_TASK_ID_PATTERN = re.compile(r"^(?:T-?)?0*(\d+)$", re.IGNORECASE)


class Status(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Source(StrEnum):
    AI = "ai"
    HUMAN = "human"


@dataclass(frozen=True)
class Task:
    id: int
    title: str
    summary: str
    status: Status
    source: Source
    agent: str | None
    files: tuple[str, ...]
    tags: tuple[str, ...]
    created_at: str
    updated_at: str
    completed_at: str | None

    @property
    def display_id(self) -> str:
        return format_task_id(self.id)


def format_task_id(task_id: int) -> str:
    """Return the display form of a task ID, e.g. 1 -> "T-0001"."""
    return f"T-{task_id:04d}"


def parse_task_id(text: str) -> int:
    """Parse "T-0001", "t-1", "T1" or "1" into the integer ID.

    Raises ValueError when the text is not a valid task ID.
    """
    match = _TASK_ID_PATTERN.match(text.strip())
    if match is None:
        raise ValueError(f"'{text}' is not a valid task ID. Use a form like T-0001 or 1.")
    task_id = int(match.group(1))
    if task_id < 1:
        raise ValueError(f"'{text}' is not a valid task ID. Task IDs start at T-0001.")
    if task_id > MAX_TASK_ID:
        raise ValueError(f"'{text}' is not a valid task ID. The number is too large.")
    return task_id
