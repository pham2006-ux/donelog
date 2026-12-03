"""Undo and Redo: `TaskStore.restore`, its input check and `donelog restore`."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import InvokeCli

from donelog.export import task_to_dict
from donelog.models import Source, Status
from donelog.store import Restore, TaskConflictError, TaskStore
from donelog.undo import MAX_CHANGES, RestoreInputError, parse_restore_input, task_from_dict


@pytest.fixture
def store(tmp_path: Path) -> Iterator[TaskStore]:
    with TaskStore.open(tmp_path / "donelog.db") as opened:
        yield opened


def _add(store: TaskStore, title: str) -> int:
    return store.add(
        title=title, summary="- did it", source=Source.AI, files=["a.py"], tags=["x"]
    ).id


# --- TaskStore.restore ---------------------------------------------------


def test_undoing_a_delete_brings_the_task_back_with_its_id_and_fields(store: TaskStore) -> None:
    _add(store, "Keep")
    task_id = _add(store, "Deleted by mistake")
    store.set_status_many([task_id], Status.DONE)
    store.record_check(task_id, confirmed=True, note="Works.")  # every field is filled in
    original = store.get(task_id)
    store.delete_many([task_id])

    store.restore([Restore(task_id, expected=None, target=original)])

    assert store.get(task_id) == original


def test_undoing_an_add_deletes_the_task(store: TaskStore) -> None:
    task_id = _add(store, "Added")

    store.restore([Restore(task_id, expected=store.get(task_id), target=None)])

    assert store.all_tasks() == []


def test_undo_then_redo_of_an_edit_gives_back_each_version(store: TaskStore) -> None:
    task_id = _add(store, "Old title")
    change = store.edit(task_id, title="New title", tags=[])

    store.restore([Restore(task_id, expected=change.task, target=change.before)])
    assert store.get(task_id) == change.before

    store.restore([Restore(task_id, expected=change.before, target=change.task)])
    assert store.get(task_id) == change.task


def test_restore_changes_nothing_when_a_task_was_changed_in_between(store: TaskStore) -> None:
    first = _add(store, "First")
    second = _add(store, "Second")
    changes = store.set_status_many([first, second], Status.DONE)
    store.edit(second, title="The AI renamed it")  # after the step, before the undo

    with pytest.raises(TaskConflictError) as raised:
        store.restore([Restore(c.task.id, expected=c.task, target=c.before) for c in changes])

    assert raised.value.task_id == second
    assert store.get(first).status is Status.DONE  # the first one did not go back either


def test_restore_of_a_deleted_task_conflicts_when_the_id_is_in_use(store: TaskStore) -> None:
    task_id = _add(store, "Here")

    with pytest.raises(TaskConflictError):
        store.restore([Restore(task_id, expected=None, target=store.get(task_id))])


def test_restore_conflicts_when_the_task_to_change_is_gone(store: TaskStore) -> None:
    task_id = _add(store, "Gone soon")
    task = store.get(task_id)
    store.delete_many([task_id])

    with pytest.raises(TaskConflictError):
        store.restore([Restore(task_id, expected=task, target=None)])


def test_a_new_task_after_undoing_an_add_still_gets_a_new_id(store: TaskStore) -> None:
    task_id = _add(store, "Added")
    store.restore([Restore(task_id, expected=store.get(task_id), target=None)])

    assert _add(store, "Next") == task_id + 1


# --- before ---------------------------------------------------------------


def test_edit_and_status_return_the_task_as_it_was(store: TaskStore) -> None:
    task_id = _add(store, "Before")
    original = store.get(task_id)

    edited = store.edit(task_id, title="After")
    moved = store.set_status_many([task_id], Status.DONE)[0]

    assert edited.before == original
    assert moved.before == edited.task


# --- the input of `donelog restore` --------------------------------------


def _document(*changes: dict[str, Any]) -> str:
    return json.dumps({"changes": list(changes)})


def test_task_from_dict_reads_what_json_output_prints(store: TaskStore) -> None:
    task = store.get(_add(store, "Round trip"))

    assert task_from_dict(task_to_dict(task)) == task


def test_parse_restore_input_reads_each_change(store: TaskStore) -> None:
    task = store.get(_add(store, "Read me"))

    items = parse_restore_input(
        _document({"id": task.id, "expected": task_to_dict(task), "task": None})
    )

    assert items == [Restore(task.id, expected=task, target=None)]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("not json", "not JSON"),
        ("[]", '"changes"'),
        ('{"changes": []}', '"changes"'),
        ('{"changes": [1]}', "JSON object"),
        ('{"changes": [{"id": true}]}', "not a task ID"),
        ('{"changes": [{"id": 0}]}', "not a task ID"),
        ('{"changes": [{"id": 1}, {"id": 1}]}', "twice"),
    ],
)
def test_parse_restore_input_rejects_bad_input(text: str, message: str) -> None:
    with pytest.raises(RestoreInputError, match=message):
        parse_restore_input(text)


def test_parse_restore_input_rejects_deeply_nested_json() -> None:
    # Some Pythons (such as 3.14 on Linux) can read this much nesting and then
    # reject it for having no "changes"; others stop with "nested too deeply".
    # Either way it must be a clear input error, never a crash.
    with pytest.raises(RestoreInputError, match='nested too deeply|"changes"'):
        parse_restore_input("[" * 100_000 + "]" * 100_000)


def test_parse_restore_input_rejects_too_many_changes() -> None:
    changes = [{"id": n, "expected": None, "task": None} for n in range(1, MAX_CHANGES + 2)]

    with pytest.raises(RestoreInputError, match="or fewer"):
        parse_restore_input(_document(*changes))


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("id", 2, "not task 1"),
        ("title", " ", "title"),
        ("title", "x" * 61, "title"),
        ("status", "finished", "finished"),
        ("files", "a.py", "list of text"),
        ("updated_at", "yesterday", "date and time"),
        # Other forms would sort in the wrong place: the list compares this text.
        ("updated_at", "2026-12-03", "must look like"),
        ("updated_at", "2026-12-03T01:00:00", "must look like"),
        ("updated_at", "2026-12-03T10:00:00+09:00", "must look like"),
        ("summary", "\ud800", "broken character"),
        ("completed_at", 5, "text"),
        ("agent", 3, "agent"),
    ],
)
def test_parse_restore_input_checks_every_field(
    store: TaskStore, key: str, value: object, message: str
) -> None:
    task = store.get(_add(store, "Checked"))
    broken = {**task_to_dict(task), key: value}

    with pytest.raises(RestoreInputError, match=message):
        parse_restore_input(_document({"id": task.id, "expected": None, "task": broken}))


# --- donelog restore -----------------------------------------------------


def _data(output: str) -> Any:
    payload = json.loads(output)
    assert payload["ok"], payload
    return payload["data"]


def test_restore_command_undoes_a_delete(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Bring me back", "-m", "- did it", "--tag", "x")
    deleted = _data(cli("delete", "--json", "--yes", "1").output)["deleted"][0]

    result = cli(
        "restore",
        "--json",
        input=_document({"id": 1, "expected": None, "task": deleted}),
    )

    assert _data(result.output) == {"restored": 1}
    assert _data(cli("show", "--json", "1").output) == deleted


def test_restore_command_undoes_an_edit_using_before(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Old")
    change = _data(cli("edit", "--json", "1", "--title=New").output)

    result = cli(
        "restore",
        "--json",
        input=_document({"id": 1, "expected": change["task"], "task": change["before"]}),
    )

    assert result.exit_code == 0, result.output
    assert "Old" in cli("show", "1").output


def test_status_json_has_before_for_each_task(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "One")

    data = _data(cli("status", "--json", "1", "done").output)

    assert data["results"][0]["before"]["status"] == "todo"
    assert data["results"][0]["task"]["status"] == "done"


def test_restore_command_reports_a_conflict(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "One")
    change = _data(cli("edit", "--json", "1", "--title=Two").output)
    cli("edit", "1", "--title=Three")  # someone else changed it after the step

    result = cli(
        "restore",
        "--json",
        input=_document({"id": 1, "expected": change["task"], "task": change["before"]}),
    )

    payload = json.loads(result.output)
    assert result.exit_code == 1
    assert payload["ok"] is False
    assert payload["error"]["code"] == "conflict"
    assert "Three" in cli("show", "1").output


def test_restore_command_rejects_bad_input(initialized: Path, cli: InvokeCli) -> None:
    result = cli("restore", "--json", input="{")

    payload = json.loads(result.output)
    assert payload["error"]["code"] == "invalid"


def test_restore_command_rejects_input_over_the_size_limit(
    initialized: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("donelog.cli.MAX_INPUT_BYTES", 10)

    result = cli("restore", "--json", input=_document({"id": 1, "expected": None, "task": None}))

    payload = json.loads(result.output)
    assert payload["error"]["code"] == "invalid"
    assert "larger" in payload["error"]["message"]


def test_restore_is_hidden_from_help(cli: InvokeCli) -> None:
    assert "restore" not in cli("--help").output
