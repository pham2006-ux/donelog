"""MCP tools for planning (todo tasks from a requirements document) and for checking done tasks."""

from pathlib import Path

import pytest
from test_mcp_server import call

from donelog.mcp_server import MAX_TODO_TASKS, SERVER_INSTRUCTIONS, create_server
from donelog.project import create_donelog_dir, db_path_for
from donelog.store import TaskStore


@pytest.fixture
def project(tmp_path: Path) -> Path:
    create_donelog_dir(tmp_path)
    TaskStore.open(db_path_for(tmp_path)).close()
    return tmp_path


def add_done(project: Path, title: str) -> str:
    _, task = call(project, "add_task", {"title": title, "summary": "- did it", "status": "done"})
    return str(task["display_id"])


# --- add_todo_tasks ----------------------------------------------------------------


def test_add_todo_tasks_registers_every_item_as_todo(project: Path) -> None:
    is_error, result = call(
        project,
        "add_todo_tasks",
        {
            "tasks": [
                {
                    "title": "ログイン画面",
                    "summary": "- メールとパスワードで入れる",
                    "tags": ["auth"],
                },
                {"title": "ログアウト", "summary": "- ヘッダーのボタンで出られる"},
            ]
        },
    )

    assert not is_error
    assert [task["title"] for task in result["added"]] == ["ログイン画面", "ログアウト"]
    assert {task["status"] for task in result["added"]} == {"todo"}
    assert result["added"][0]["agent"] == "claude-code"
    assert result["added"][0]["tags"] == ["auth"]
    assert result["skipped"] == []


def test_add_todo_tasks_skips_titles_that_already_exist(project: Path) -> None:
    existing = add_done(project, "ログイン画面")

    _, result = call(
        project,
        "add_todo_tasks",
        {
            "tasks": [
                {"title": "ログイン画面", "summary": "- again"},
                {"title": "ログアウト", "summary": "- new"},
                {"title": "ログアウト", "summary": "- twice in one list"},
            ]
        },
    )

    assert [task["title"] for task in result["added"]] == ["ログアウト"]
    assert result["skipped"] == [
        {"title": "ログイン画面", "existing_id": existing},
        {"title": "ログアウト", "existing_id": result["added"][0]["display_id"]},
    ]


def test_add_todo_tasks_adds_nothing_when_one_item_is_invalid(project: Path) -> None:
    is_error, message = call(
        project,
        "add_todo_tasks",
        {"tasks": [{"title": "ok", "summary": "- s"}, {"title": "x" * 61, "summary": "- s"}]},
    )

    assert is_error
    assert "60 characters" in message
    _, listed = call(project, "list_tasks", {})
    assert listed["count"] == 0


def test_add_todo_tasks_limits_the_number_of_items(project: Path) -> None:
    items = [{"title": f"t{i}", "summary": "- s"} for i in range(MAX_TODO_TASKS + 1)]

    is_error, message = call(project, "add_todo_tasks", {"tasks": items})

    assert is_error
    assert str(MAX_TODO_TASKS) in message


def test_add_task_starts_a_planned_task_with_the_same_title(project: Path) -> None:
    call(project, "add_todo_tasks", {"tasks": [{"title": "掛け算", "summary": "- mul を作る"}]})

    is_error, task = call(
        project,
        "add_task",
        {
            "title": "掛け算",
            "summary": "- calc.py に mul を足す",
            "status": "in_progress",
            "files": ["calc.py"],
            "tags": ["calc"],
        },
    )

    assert not is_error
    assert task["reused"] is True
    assert task["display_id"] == "T-0001"
    assert task["status"] == "in_progress"
    assert task["summary"] == "- mul を作る\n- calc.py に mul を足す"  # the agreed plan is kept
    assert task["files"] == ["calc.py"]
    assert task["tags"] == ["calc"]
    _, listed = call(project, "list_tasks", {})
    assert listed["count"] == 1


def test_add_task_never_moves_a_started_task_back_to_todo(project: Path) -> None:
    call(project, "add_task", {"title": "掛け算", "summary": "- s", "status": "in_progress"})

    _, task = call(project, "add_task", {"title": "掛け算", "summary": "- s", "status": "todo"})

    assert task["reused"] is False
    assert task["display_id"] == "T-0002"
    _, first = call(project, "get_task", {"id": "T-0001"})
    assert first["status"] == "in_progress"


def test_add_task_with_the_title_of_a_done_task_adds_a_new_one(project: Path) -> None:
    add_done(project, "掛け算")

    _, task = call(project, "add_task", {"title": "掛け算", "summary": "- again"})

    assert task["display_id"] == "T-0002"
    assert task["reused"] is False


# --- list_unverified_tasks and verify_task --------------------------------------------


def test_list_unverified_tasks_returns_done_tasks_not_checked_yet(project: Path) -> None:
    add_done(project, "First")
    second = add_done(project, "Second")
    call(project, "add_task", {"title": "Open", "summary": "- plan"})

    _, result = call(project, "list_unverified_tasks", {"limit": 1})

    assert result["total"] == 2
    assert result["count"] == 1
    assert result["tasks"][0]["display_id"] == second


def test_verify_task_confirmed_marks_it_verified(project: Path) -> None:
    task_id = add_done(project, "Login")

    is_error, task = call(
        project, "verify_task", {"id": task_id, "result": "confirmed", "note": "Tests pass."}
    )

    assert not is_error
    assert task["status"] == "done"
    assert task["verified_at"] is not None
    assert task["check_note"] == "Tests pass."
    _, result = call(project, "list_unverified_tasks", {})
    assert result["total"] == 0


def test_verify_task_not_done_moves_it_back_with_the_note(project: Path) -> None:
    task_id = add_done(project, "Login")

    _, task = call(
        project,
        "verify_task",
        {"id": task_id, "result": "not_done", "note": "ログインすると 500 エラーになる"},
    )

    assert task["status"] == "in_progress"
    assert task["verified_at"] is None
    assert task["check_note"] == "ログインすると 500 エラーになる"


def test_verify_task_refuses_a_task_that_is_not_done(project: Path) -> None:
    _, task = call(project, "add_task", {"title": "Open", "summary": "- plan"})

    is_error, message = call(
        project, "verify_task", {"id": task["id"], "result": "confirmed", "note": "ok"}
    )

    assert is_error
    assert "not done" in message


def test_verify_task_needs_a_note(project: Path) -> None:
    task_id = add_done(project, "Login")

    is_error, message = call(
        project, "verify_task", {"id": task_id, "result": "confirmed", "note": " "}
    )

    assert is_error
    assert "Note must not be empty" in message


# --- what the agent is told ---------------------------------------------------------


def test_instructions_explain_planning_and_checking() -> None:
    assert "add_todo_tasks" in SERVER_INSTRUCTIONS
    assert "list_unverified_tasks" in SERVER_INSTRUCTIONS
    assert "verify_task" in SERVER_INSTRUCTIONS
    assert "permission" in SERVER_INSTRUCTIONS


def test_server_uses_the_instructions(project: Path) -> None:
    assert create_server(project).instructions == SERVER_INSTRUCTIONS
