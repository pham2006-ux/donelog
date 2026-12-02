"""SQLite storage for tasks.

Each project keeps its tasks in `.tasklog/tasklog.db`. The schema version is stored
in SQLite's `user_version` so that future versions can migrate old databases.
"""

import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from tasklog.models import TITLE_MAX_LENGTH, Source, Status, Task, format_task_id

SCHEMA_VERSION = 1

_SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    summary      TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'todo'
                 CHECK (status IN ('todo', 'in_progress', 'done')),
    source       TEXT NOT NULL CHECK (source IN ('ai', 'human')),
    agent        TEXT,
    files        TEXT NOT NULL DEFAULT '[]',
    tags         TEXT NOT NULL DEFAULT '[]',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_updated ON tasks (updated_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks (status);
"""

_ORDER_NEWEST_FIRST = "ORDER BY updated_at DESC, id DESC"
_LIKE_ESCAPE = "\\"
_KEYWORD_CONDITION = (
    "(title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\'"
    " OR EXISTS (SELECT 1 FROM json_each(tasks.files) WHERE value LIKE ? ESCAPE '\\')"
    " OR EXISTS (SELECT 1 FROM json_each(tasks.tags) WHERE value LIKE ? ESCAPE '\\'))"
)

Clock = Callable[[], datetime]


class TaskStoreError(Exception):
    """Base class for errors raised by TaskStore."""


class TaskNotFoundError(TaskStoreError):
    def __init__(self, task_id: int) -> None:
        super().__init__(f"Task {format_task_id(task_id)} was not found.")
        self.task_id = task_id


class TaskValidationError(TaskStoreError, ValueError):
    """Raised when task input does not meet the data rules."""


class SchemaVersionError(TaskStoreError):
    """Raised when the database was created by a newer tasklog."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _to_iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _clean_title(title: str) -> str:
    # Line breaks and tabs become single spaces so a title always fits on one line.
    cleaned = " ".join(title.split())
    if not cleaned:
        raise TaskValidationError("Title must not be empty.")
    if len(cleaned) > TITLE_MAX_LENGTH:
        raise TaskValidationError(
            f"Title must be {TITLE_MAX_LENGTH} characters or fewer (got {len(cleaned)})."
        )
    return cleaned


def _clean_items(items: Iterable[str], *, is_path: bool = False) -> tuple[str, ...]:
    """Strip blanks, drop empty items and duplicates, keep the original order."""
    cleaned: list[str] = []
    for item in items:
        value = item.strip()
        if is_path:
            value = value.replace("\\", "/")
        if value and value not in cleaned:
            cleaned.append(value)
    return tuple(cleaned)


def _to_json(items: Sequence[str]) -> str:
    return json.dumps(list(items), ensure_ascii=False)


def _clean_summary(summary: str, source: Source) -> str:
    cleaned = summary.strip()
    if not cleaned and source is Source.AI:
        raise TaskValidationError(
            "Summary must not be empty. Describe what was done in 3 to 5 bullet points."
        )
    return cleaned


def _like_pattern(term: str) -> str:
    escaped = (
        term.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
        .replace("%", _LIKE_ESCAPE + "%")
        .replace("_", _LIKE_ESCAPE + "_")
    )
    return f"%{escaped}%"


def _row_to_task(row: sqlite3.Row) -> Task:
    return Task(
        id=row["id"],
        title=row["title"],
        summary=row["summary"],
        status=Status(row["status"]),
        source=Source(row["source"]),
        agent=row["agent"],
        files=tuple(json.loads(row["files"])),
        tags=tuple(json.loads(row["tags"])),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        completed_at=row["completed_at"],
    )


class TaskStore:
    """Read and write tasks in one project's SQLite database."""

    def __init__(self, conn: sqlite3.Connection, clock: Clock = _utc_now) -> None:
        self._conn = conn
        self._clock = clock

    @classmethod
    def open(cls, path: Path, clock: Clock = _utc_now) -> Self:
        conn = sqlite3.connect(path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            _migrate(conn)
        except Exception:
            conn.close()
            raise
        return cls(conn, clock)

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # --- writing ----------------------------------------------------------

    def add(
        self,
        title: str,
        summary: str,
        status: Status = Status.TODO,
        source: Source = Source.HUMAN,
        agent: str | None = None,
        files: Iterable[str] = (),
        tags: Iterable[str] = (),
    ) -> Task:
        row = self._prepare_row(title, summary, status, source, agent, files, tags)
        with self._conn:
            cursor = self._conn.execute(_INSERT_SQL, row)
        return self.get(int(cursor.lastrowid or 0))

    def add_many(self, items: Iterable[Mapping[str, Any]]) -> int:
        """Add many tasks in one transaction. Each item holds `add()` arguments."""
        rows = [self._prepare_row(**_add_defaults(item)) for item in items]
        with self._conn:
            self._conn.executemany(_INSERT_SQL, rows)
        return len(rows)

    def update(
        self,
        task_id: int,
        status: Status | None = None,
        summary: str | None = None,
    ) -> Task:
        current = self.get(task_id)
        if status is None and summary is None:
            return current

        new_status = Status(status) if status is not None else current.status
        now = _to_iso(self._clock())
        if new_status is not Status.DONE:
            completed_at = None
        elif current.status is Status.DONE:
            completed_at = current.completed_at
        else:
            completed_at = now

        if summary is not None and not summary.strip():
            raise TaskValidationError("Summary must not be empty.")
        new_summary = summary.strip() if summary is not None else current.summary
        with self._conn:
            self._conn.execute(
                "UPDATE tasks SET status = ?, summary = ?, updated_at = ?, completed_at = ?"
                " WHERE id = ?",
                (new_status.value, new_summary, now, completed_at, task_id),
            )
        return self.get(task_id)

    # --- reading ----------------------------------------------------------

    def get(self, task_id: int) -> Task:
        row = self._conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise TaskNotFoundError(task_id)
        return _row_to_task(row)

    def list_tasks(self, status: Status | None = None, limit: int | None = None) -> list[Task]:
        return self.search("", status=status, limit=limit)

    def search(
        self,
        query: str,
        status: Status | None = None,
        limit: int | None = None,
    ) -> list[Task]:
        """Find tasks that contain every keyword in `query`, newest first.

        Keywords are separated by spaces. Each keyword may appear in the title,
        summary, a file path or a tag. Matching is a plain substring match, so
        short Japanese words such as "認証" are found too.
        """
        conditions: list[str] = []
        params: list[Any] = []
        for term in query.split():
            pattern = _like_pattern(term)
            # Paths are stored with "/", so "src\app.py" must also find "src/app.py".
            path_pattern = _like_pattern(term.replace("\\", "/"))
            conditions.append(_KEYWORD_CONDITION)
            params.extend([pattern, pattern, path_pattern, pattern])
        if status is not None:
            conditions.append("status = ?")
            params.append(Status(status).value)

        sql = "SELECT * FROM tasks"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " " + _ORDER_NEWEST_FIRST
        if limit is not None and limit > 0:
            sql += " LIMIT ?"
            params.append(limit)

        return [_row_to_task(row) for row in self._conn.execute(sql, params)]

    def count(self, status: Status | None = None) -> int:
        if status is None:
            row = self._conn.execute("SELECT COUNT(*) FROM tasks").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = ?", (Status(status).value,)
            ).fetchone()
        return int(row[0])

    def all_tasks(self) -> list[Task]:
        """Return every task, oldest first (by ID)."""
        return [_row_to_task(row) for row in self._conn.execute("SELECT * FROM tasks ORDER BY id")]

    # --- helpers ----------------------------------------------------------

    def _prepare_row(
        self,
        title: str,
        summary: str,
        status: Status,
        source: Source,
        agent: str | None,
        files: Iterable[str],
        tags: Iterable[str],
    ) -> tuple[Any, ...]:
        status = Status(status)
        source = Source(source)
        now = _to_iso(self._clock())
        return (
            _clean_title(title),
            _clean_summary(summary, source),
            status.value,
            source.value,
            (agent or "").strip() or None,
            _to_json(_clean_items(files, is_path=True)),
            _to_json(_clean_items(tags)),
            now,
            now,
            now if status is Status.DONE else None,
        )


_INSERT_SQL = (
    "INSERT INTO tasks (title, summary, status, source, agent, files, tags,"
    " created_at, updated_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def _add_defaults(item: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "status": Status.TODO,
        "source": Source.HUMAN,
        "agent": None,
        "files": (),
        "tags": (),
        **item,
    }


def _migrate(conn: sqlite3.Connection) -> None:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version > SCHEMA_VERSION:
        raise SchemaVersionError(
            f"This task log was created by a newer version of tasklog "
            f"(schema {version}; this version supports up to {SCHEMA_VERSION}). "
            "Please upgrade tasklog."
        )
    if version < 1:
        with conn:
            conn.executescript(_SCHEMA_V1)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
