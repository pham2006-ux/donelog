"""SQLite storage for tasks.

Each project keeps its tasks in `.donelog/donelog.db`. The schema version is stored
in SQLite's `user_version` so that future versions can migrate old databases.
"""

import json
import sqlite3
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from donelog.models import TITLE_MAX_LENGTH, Source, Status, Task, format_task_id

SCHEMA_VERSION = 2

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

# Schema 2: whether an AI has checked that a done task is really finished.
_SCHEMA_V2 = """
ALTER TABLE tasks ADD COLUMN verified_at TEXT;
ALTER TABLE tasks ADD COLUMN checked_at TEXT;
ALTER TABLE tasks ADD COLUMN check_note TEXT NOT NULL DEFAULT '';
"""

_ORDER_NEWEST_FIRST = "ORDER BY updated_at DESC, id DESC"
_UNVERIFIED = "status = 'done' AND verified_at IS NULL"
# add_or_resume() only moves a task forward along this order.
_STATUS_RANK = {Status.TODO: 0, Status.IN_PROGRESS: 1, Status.DONE: 2}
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
    """Raised when the database was created by a newer donelog."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _to_iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _normalize_title(title: str) -> str:
    # Line breaks and tabs become single spaces so a title always fits on one line.
    return " ".join(title.split())


def _append_text(old: str, new: str) -> str:
    """`old` with `new` on the lines below it, unless `new` is empty or already there."""
    if not new or new in old:
        return old
    return f"{old}\n{new}" if old else new


def _clean_title(title: str) -> str:
    cleaned = _normalize_title(title)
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
        verified_at=row["verified_at"],
        checked_at=row["checked_at"],
        check_note=row["check_note"],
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

    def add_new(
        self, items: Iterable[Mapping[str, Any]]
    ) -> tuple[list[Task], list[tuple[str, int]]]:
        """Add the tasks whose titles are not in the task log yet, in one transaction.

        A title that is already in the log (whatever its status) or earlier in
        `items` is skipped. Every item is checked first, so one bad item means
        nothing is added. Returns the added tasks, and the title and the ID of the
        existing task for each skipped item.
        """
        rows = [self._prepare_row(**_add_defaults(item)) for item in items]
        added_ids: list[int] = []
        skipped: list[tuple[str, int]] = []
        with self._write():
            known: dict[str, int] = {}
            for row in rows:
                title = row[0]
                existing_id = known.get(title)
                if existing_id is None:
                    existing = self.find_by_title(title)
                    existing_id = None if existing is None else existing.id
                if existing_id is not None:
                    skipped.append((title, existing_id))
                    known[title] = existing_id
                    continue
                new_id = int(self._conn.execute(_INSERT_SQL, row).lastrowid or 0)
                known[title] = new_id
                added_ids.append(new_id)
        return [self.get(task_id) for task_id in added_ids], skipped

    def add_or_resume(
        self,
        title: str,
        summary: str,
        status: Status = Status.TODO,
        source: Source = Source.HUMAN,
        agent: str | None = None,
        files: Iterable[str] = (),
        tags: Iterable[str] = (),
    ) -> tuple[Task, bool]:
        """Add a task, or move on the open task that already has this title.

        An open task (todo or in progress) with exactly this title is reused when
        `status` moves it forward or keeps it where it is. A task is never moved
        back this way: then a new task is added. A reused task keeps its summary
        (for example the plan the user agreed to) and gets the new text below it.
        Returns the task and whether an existing task was reused.
        """
        files, tags = tuple(files), tuple(tags)
        status = Status(status)
        row = self._prepare_row(title, summary, status, source, agent, files, tags)
        with self._write():
            planned = self.find_open_by_title(row[0])
            if planned is not None and _STATUS_RANK[status] >= _STATUS_RANK[planned.status]:
                summary_text = _append_text(planned.summary, row[1])
                self._update_row(planned, status, summary_text, files, tags)
                task_id, reused = planned.id, True
            else:
                task_id = int(self._conn.execute(_INSERT_SQL, row).lastrowid or 0)
                reused = False
        return self.get(task_id), reused

    def record_check(self, task_id: int, *, confirmed: bool, note: str) -> Task:
        """Record that an AI checked whether a done task is really finished.

        Confirmed: the task stays done and is marked as verified.
        Not confirmed: the task goes back to in progress. The note is kept in both cases.
        """
        cleaned_note = note.strip()
        if not cleaned_note:
            raise TaskValidationError("Note must not be empty. Write what you checked.")
        with self._write():
            current = self.get(task_id)
            if current.status is not Status.DONE:
                raise TaskValidationError(
                    f"{current.display_id} is not done, so there is nothing to check."
                )
            now = _to_iso(self._clock())
            if confirmed:
                self._conn.execute(
                    "UPDATE tasks SET verified_at = ?, checked_at = ?, check_note = ? WHERE id = ?",
                    (now, now, cleaned_note, task_id),
                )
            else:
                self._conn.execute(
                    "UPDATE tasks SET status = ?, completed_at = NULL, verified_at = NULL,"
                    " checked_at = ?, check_note = ?, updated_at = ? WHERE id = ?",
                    (Status.IN_PROGRESS.value, now, cleaned_note, now, task_id),
                )
        return self.get(task_id)

    def update(
        self,
        task_id: int,
        status: Status | None = None,
        summary: str | None = None,
        files: Iterable[str] = (),
        tags: Iterable[str] = (),
    ) -> Task:
        """Change the status and/or summary. `files` and `tags` are added to the existing ones.

        The verified mark is removed when the status, the summary or the files
        change, because the earlier check no longer covers the task as it is now.
        New tags alone keep it.
        """
        if summary is not None and not summary.strip():
            raise TaskValidationError("Summary must not be empty.")
        with self._write():
            current = self.get(task_id)
            self._update_row(
                current, status, summary.strip() if summary is not None else None, files, tags
            )
        return self.get(task_id)

    # --- writing helpers --------------------------------------------------

    @contextmanager
    def _write(self) -> Iterator[None]:
        """One write transaction that also covers the reads before the write.

        BEGIN IMMEDIATE takes the write lock at once, so another process (the CLI,
        the MCP server or the VS Code extension) cannot change a task in between.
        """
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            if self._conn.in_transaction:
                self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    def _update_row(
        self,
        current: Task,
        status: Status | None,
        summary: str | None,
        files: Iterable[str],
        tags: Iterable[str],
    ) -> None:
        """Write the changes to one task. Call inside `_write()`."""
        new_status = Status(status) if status is not None else current.status
        new_summary = summary if summary is not None else current.summary
        new_files = _clean_items([*current.files, *files], is_path=True)
        new_tags = _clean_items([*current.tags, *tags])
        unchanged = (current.status, current.summary, current.files, current.tags)
        if (new_status, new_summary, new_files, new_tags) == unchanged:
            return

        now = _to_iso(self._clock())
        if new_status is not Status.DONE:
            completed_at = None
        elif current.status is Status.DONE:
            completed_at = current.completed_at
        else:
            completed_at = now
        keeps_check = (
            new_status is current.status
            and new_summary == current.summary
            and new_files == current.files
        )
        self._conn.execute(
            "UPDATE tasks SET status = ?, summary = ?, files = ?, tags = ?, updated_at = ?,"
            " completed_at = ?, verified_at = ? WHERE id = ?",
            (
                new_status.value,
                new_summary,
                _to_json(new_files),
                _to_json(new_tags),
                now,
                completed_at,
                current.verified_at if keeps_check else None,
                current.id,
            ),
        )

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

    def find_by_title(self, title: str) -> Task | None:
        """The newest task with exactly this title (spaces cleaned up as when adding)."""
        cleaned = _normalize_title(title)
        row = self._conn.execute(
            f"SELECT * FROM tasks WHERE title = ? {_ORDER_NEWEST_FIRST} LIMIT 1", (cleaned,)
        ).fetchone()
        return None if row is None else _row_to_task(row)

    def find_open_by_title(self, title: str) -> Task | None:
        """The newest todo or in-progress task with exactly this title."""
        cleaned = _normalize_title(title)
        row = self._conn.execute(
            "SELECT * FROM tasks WHERE title = ? AND status IN ('todo', 'in_progress')"
            f" {_ORDER_NEWEST_FIRST} LIMIT 1",
            (cleaned,),
        ).fetchone()
        return None if row is None else _row_to_task(row)

    def list_unverified(self, limit: int | None = None) -> list[Task]:
        """Done tasks that no AI has checked yet, most recently completed first."""
        sql = f"SELECT * FROM tasks WHERE {_UNVERIFIED} ORDER BY completed_at DESC, id DESC"
        params: list[Any] = []
        if limit is not None and limit > 0:
            sql += " LIMIT ?"
            params.append(limit)
        return [_row_to_task(row) for row in self._conn.execute(sql, params)]

    def count_unverified(self) -> int:
        row = self._conn.execute(f"SELECT COUNT(*) FROM tasks WHERE {_UNVERIFIED}").fetchone()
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


def _user_version(conn: sqlite3.Connection) -> int:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version > SCHEMA_VERSION:
        raise SchemaVersionError(
            f"This task log was created by a newer version of donelog "
            f"(schema {version}; this version supports up to {SCHEMA_VERSION}). "
            "Please upgrade donelog."
        )
    return version


def _statements(script: str) -> list[str]:
    return [statement.strip() for statement in script.split(";") if statement.strip()]


def _migrate(conn: sqlite3.Connection) -> None:
    """Create the tables, or bring an older database up to SCHEMA_VERSION.

    All steps run in one write transaction, so a failed upgrade changes nothing.
    The version is read again inside it because the MCP server and the CLI may
    open the same old database at the same moment.
    """
    if _user_version(conn) == SCHEMA_VERSION:
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = _user_version(conn)
        steps: list[str] = []
        if version < 1:
            steps += _statements(_SCHEMA_V1)
        if version < 2:
            steps += _statements(_SCHEMA_V2)
        for statement in steps:
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:  # SQLite may have rolled back already
            conn.execute("ROLLBACK")
        raise
