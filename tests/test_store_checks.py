"""Schema 2: adding many todo tasks at once, and recording whether done tasks were verified."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from test_store import make_fake_clock

from donelog.models import Source, Status
from donelog.store import SCHEMA_VERSION, TaskStore, TaskValidationError

# The table as donelog 0.1.0 created it (schema 1).
SCHEMA_V1_SQL = """
CREATE TABLE tasks (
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
INSERT INTO tasks (title, summary, status, source, created_at, updated_at, completed_at)
VALUES ('Old task', '- did it', 'done', 'ai',
        '2026-12-01T09:00:00+00:00', '2026-12-01T09:00:00+00:00', '2026-12-01T09:00:00+00:00');
PRAGMA user_version = 1;
"""


@pytest.fixture
def store(tmp_path: Path) -> Iterator[TaskStore]:
    with TaskStore.open(tmp_path / "donelog.db", clock=make_fake_clock()) as opened:
        yield opened


def done_task(store: TaskStore, title: str = "Login") -> int:
    return store.add(title=title, summary="- did it", status=Status.DONE, source=Source.AI).id


# --- upgrading an old database ---------------------------------------------------


def test_schema_1_database_is_upgraded_and_keeps_its_tasks(tmp_path: Path) -> None:
    db = tmp_path / "donelog.db"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript(SCHEMA_V1_SQL)

    with TaskStore.open(db) as store:
        task = store.get(1)

    assert task.title == "Old task"
    assert task.status is Status.DONE
    assert task.verified_at is None
    assert task.check_note == ""
    with closing(sqlite3.connect(db)) as conn, conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_upgraded_database_can_be_opened_again(tmp_path: Path) -> None:
    db = tmp_path / "donelog.db"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript(SCHEMA_V1_SQL)
    TaskStore.open(db).close()

    with TaskStore.open(db) as store:
        assert store.count() == 1


# --- adding many todo tasks --------------------------------------------------------


def todo_item(title: str, summary: str = "- plan") -> dict[str, object]:
    return {"title": title, "summary": summary, "source": Source.AI}


def test_add_new_returns_the_new_tasks_in_order(store: TaskStore) -> None:
    added, skipped = store.add_new([todo_item("Login screen"), todo_item("Logout")])

    assert [task.title for task in added] == ["Login screen", "Logout"]
    assert all(task.status is Status.TODO for task in added)
    assert skipped == []
    assert store.count() == 2


def test_add_new_skips_titles_in_the_log_and_repeated_ones(store: TaskStore) -> None:
    done_id = done_task(store, "Login screen")

    added, skipped = store.add_new(
        [todo_item("Login screen"), todo_item("Logout"), todo_item(" Logout ")]
    )

    assert [task.title for task in added] == ["Logout"]
    assert skipped == [("Login screen", done_id), ("Logout", added[0].id)]


def test_add_new_adds_nothing_when_one_item_is_invalid(store: TaskStore) -> None:
    with pytest.raises(TaskValidationError):
        store.add_new([todo_item("Fine"), todo_item("x" * 61)])

    assert store.count() == 0


# --- starting a planned task -------------------------------------------------------


def test_add_or_resume_starts_the_planned_task_and_keeps_its_summary(store: TaskStore) -> None:
    planned = store.add(title="Login", summary="- done when tests pass", source=Source.AI)

    task, reused = store.add_or_resume(
        "Login", "- start with the form", Status.IN_PROGRESS, Source.AI, files=["login.py"]
    )

    assert reused
    assert task.id == planned.id
    assert task.status is Status.IN_PROGRESS
    assert task.summary == "- done when tests pass\n- start with the form"
    assert task.files == ("login.py",)
    assert store.count() == 1


def test_add_or_resume_never_moves_a_task_back(store: TaskStore) -> None:
    started = store.add(title="Login", summary="- s", status=Status.IN_PROGRESS)

    task, reused = store.add_or_resume("Login", "- s", Status.TODO, Source.AI)

    assert not reused
    assert task.id != started.id
    assert store.get(started.id).status is Status.IN_PROGRESS


def test_add_or_resume_adds_a_new_task_when_only_a_done_one_has_the_title(
    store: TaskStore,
) -> None:
    done_id = done_task(store, "Login")

    task, reused = store.add_or_resume("Login", "- again", Status.IN_PROGRESS, Source.AI)

    assert not reused
    assert task.id != done_id


def test_update_can_add_files_and_tags(store: TaskStore) -> None:
    task = store.add(title="Login", summary="", files=["a.py"], tags=["auth"])

    updated = store.update(task.id, files=["b.py", "a.py"], tags=["ui"])

    assert updated.files == ("a.py", "b.py")
    assert updated.tags == ("auth", "ui")


def test_find_open_by_title_skips_done_tasks(store: TaskStore) -> None:
    done_task(store, "Login")
    assert store.find_open_by_title("Login") is None

    planned = store.add(title="Login", summary="")
    assert store.find_open_by_title("Login") == planned


def test_find_by_title_ignores_extra_spaces(store: TaskStore) -> None:
    task = store.add(title="Login  screen", summary="")

    assert store.find_by_title(" Login screen ") == task
    assert store.find_by_title("Logout") is None


# --- verifying done tasks --------------------------------------------------------


def test_new_done_task_is_not_verified(store: TaskStore) -> None:
    task = store.get(done_task(store))

    assert task.verified_at is None
    assert not task.verified


def test_confirmed_check_marks_the_task_verified(store: TaskStore) -> None:
    task_id = done_task(store)
    before = store.get(task_id)

    task = store.record_check(task_id, confirmed=True, note="Tests pass and the screen works.")

    assert task.verified
    assert task.status is Status.DONE
    assert task.check_note == "Tests pass and the screen works."
    assert task.checked_at == task.verified_at
    assert task.updated_at == before.updated_at  # a check is not new work


def test_failed_check_moves_the_task_back_with_the_note(store: TaskStore) -> None:
    task_id = done_task(store)

    task = store.record_check(task_id, confirmed=False, note="Logging in still fails with 500.")

    assert task.status is Status.IN_PROGRESS
    assert task.completed_at is None
    assert not task.verified
    assert task.check_note == "Logging in still fails with 500."
    assert task.checked_at is not None


def test_check_needs_a_note(store: TaskStore) -> None:
    task_id = done_task(store)

    with pytest.raises(TaskValidationError):
        store.record_check(task_id, confirmed=True, note="  ")


def test_only_done_tasks_can_be_checked(store: TaskStore) -> None:
    task = store.add(title="Not yet", summary="")

    with pytest.raises(TaskValidationError, match="not done"):
        store.record_check(task.id, confirmed=True, note="Looks fine.")


def test_changing_the_status_removes_the_verified_mark_but_keeps_the_note(
    store: TaskStore,
) -> None:
    task_id = done_task(store)
    store.record_check(task_id, confirmed=True, note="Checked.")

    store.update(task_id, status=Status.IN_PROGRESS)
    task = store.update(task_id, status=Status.DONE)

    assert not task.verified
    assert task.check_note == "Checked."


def test_changing_the_summary_or_files_removes_the_verified_mark(store: TaskStore) -> None:
    first = done_task(store, "First")
    second = done_task(store, "Second")
    store.record_check(first, confirmed=True, note="Checked.")
    store.record_check(second, confirmed=True, note="Checked.")

    assert not store.update(first, summary="- did it\n- and more").verified
    assert not store.update(second, files=["new.py"]).verified


def test_new_tags_alone_keep_the_verified_mark(store: TaskStore) -> None:
    task_id = done_task(store)
    store.record_check(task_id, confirmed=True, note="Checked.")

    assert store.update(task_id, tags=["auth"]).verified


def test_update_without_changes_keeps_the_update_time(store: TaskStore) -> None:
    task_id = done_task(store)
    before = store.get(task_id)

    after = store.update(task_id, status=Status.DONE, summary="- did it")

    assert after.updated_at == before.updated_at


def test_unverified_lists_done_tasks_without_a_check_newest_first(store: TaskStore) -> None:
    first = done_task(store, "First")
    second = done_task(store, "Second")
    checked = done_task(store, "Checked")
    store.add(title="Open", summary="")
    store.record_check(checked, confirmed=True, note="ok")

    tasks = store.list_unverified()

    assert [task.id for task in tasks] == [second, first]
    assert store.count_unverified() == 2
    assert [task.id for task in store.list_unverified(limit=1)] == [second]
