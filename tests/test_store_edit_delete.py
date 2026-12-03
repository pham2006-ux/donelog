"""Editing, deleting and changing the status of several tasks (a person's hand work)."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from donelog.models import Source, Status
from donelog.store import TaskNotFoundError, TaskStore, TaskValidationError


@pytest.fixture
def store(tmp_path: Path) -> Iterator[TaskStore]:
    with TaskStore.open(tmp_path / "donelog.db") as opened:
        yield opened


def _add(store: TaskStore, title: str, status: Status = Status.TODO) -> int:
    return store.add(title=title, summary="- did it", status=status, source=Source.AI).id


# --- edit -----------------------------------------------------------------


def test_edit_replaces_only_the_given_fields(store: TaskStore) -> None:
    task_id = store.add(
        title="Login", summary="- old", source=Source.AI, files=["a.py"], tags=["auth"]
    ).id

    task, changed, _ = store.edit(task_id, title=" Login page ", files=["b.py", "c.py"])

    assert changed
    assert task.title == "Login page"
    assert task.files == ("b.py", "c.py")
    assert task.summary == "- old"
    assert task.tags == ("auth",)


def test_edit_can_empty_the_summary_files_and_tags(store: TaskStore) -> None:
    task_id = store.add(
        title="Login", summary="- old", source=Source.AI, files=["a.py"], tags=["auth"]
    ).id

    task = store.edit(task_id, summary="  ", files=[], tags=[]).task

    assert (task.summary, task.files, task.tags) == ("", (), ())


def test_edit_without_changes_reports_unchanged_and_keeps_the_update_time(
    store: TaskStore,
) -> None:
    task_id = _add(store, "Same")
    before = store.get(task_id)

    task, changed, _ = store.edit(task_id, title="Same", summary="- did it")

    assert not changed
    assert task.updated_at == before.updated_at


def test_edit_rejects_an_empty_or_long_title(store: TaskStore) -> None:
    task_id = _add(store, "Keep")

    with pytest.raises(TaskValidationError):
        store.edit(task_id, title="  ")
    with pytest.raises(TaskValidationError):
        store.edit(task_id, title="x" * 61)
    assert store.get(task_id).title == "Keep"


def test_edit_to_done_sets_the_completion_time_and_back_clears_it(store: TaskStore) -> None:
    task_id = _add(store, "Finish")

    done = store.edit(task_id, status=Status.DONE).task
    reopened = store.edit(task_id, status=Status.IN_PROGRESS).task

    assert done.completed_at is not None
    assert reopened.completed_at is None


def test_editing_the_summary_removes_the_verified_mark_but_a_new_title_keeps_it(
    store: TaskStore,
) -> None:
    task_id = _add(store, "Checked", Status.DONE)
    store.record_check(task_id, confirmed=True, note="Works.")

    renamed = store.edit(task_id, title="Checked and renamed").task
    rewritten = store.edit(task_id, summary="- something else").task

    assert renamed.verified_at is not None
    assert rewritten.verified_at is None


def test_edit_of_a_missing_task_raises(store: TaskStore) -> None:
    with pytest.raises(TaskNotFoundError):
        store.edit(99, title="Nope")


# --- several statuses at once --------------------------------------------


def test_set_status_many_changes_each_task_and_reports_which_changed(store: TaskStore) -> None:
    first = _add(store, "First")
    second = _add(store, "Second", Status.DONE)

    results = store.set_status_many([first, second, first], Status.DONE)

    assert [(task.id, task.status, changed) for task, changed, _ in results] == [
        (first, Status.DONE, True),
        (second, Status.DONE, False),
    ]


def test_set_status_many_changes_nothing_when_one_id_is_missing(store: TaskStore) -> None:
    task_id = _add(store, "Stay")

    with pytest.raises(TaskNotFoundError):
        store.set_status_many([task_id, 99], Status.DONE)

    assert store.get(task_id).status is Status.TODO


# --- delete ---------------------------------------------------------------


def test_delete_many_removes_the_tasks_and_returns_them(store: TaskStore) -> None:
    keep = _add(store, "Keep")
    first = _add(store, "Delete me")
    second = _add(store, "Delete me too")

    deleted = store.delete_many([first, second])

    assert [task.title for task in deleted] == ["Delete me", "Delete me too"]
    assert [task.id for task in store.all_tasks()] == [keep]


def test_delete_many_deletes_nothing_when_one_id_is_missing(store: TaskStore) -> None:
    task_id = _add(store, "Stay")

    with pytest.raises(TaskNotFoundError):
        store.delete_many([task_id, 99])

    assert store.get(task_id).title == "Stay"


def test_a_deleted_id_is_never_given_to_a_new_task(store: TaskStore) -> None:
    _add(store, "First")
    newest = _add(store, "Newest")
    store.delete_many([newest])

    assert _add(store, "After") == newest + 1
