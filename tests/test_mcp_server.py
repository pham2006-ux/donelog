import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.types import Implementation

from donelog.mcp_server import create_server
from donelog.project import create_donelog_dir, db_path_for
from donelog.store import TaskStore

EXPECTED_TOOLS = {
    "add_task",
    "update_task",
    "search_tasks",
    "list_tasks",
    "get_task",
    "add_todo_tasks",
    "list_unverified_tasks",
    "verify_task",
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    create_donelog_dir(tmp_path)
    TaskStore.open(db_path_for(tmp_path)).close()
    return tmp_path


def call(project_dir: Path, tool: str, arguments: dict[str, Any]) -> tuple[bool, Any]:
    """Call one tool through a real MCP client. Returns (is_error, parsed result)."""

    async def run() -> tuple[bool, Any]:
        client_info = Implementation(name="claude-code", version="test")
        async with Client(create_server(project_dir), client_info=client_info) as client:
            result = await client.call_tool(tool, arguments)
        text = result.content[0].text
        if result.is_error:
            return True, text
        return False, json.loads(text)

    return asyncio.run(run())


def list_tool_names(project_dir: Path) -> set[str]:
    async def run() -> set[str]:
        async with Client(create_server(project_dir)) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    return asyncio.run(run())


def test_server_offers_its_tools(project: Path) -> None:
    assert list_tool_names(project) == EXPECTED_TOOLS


def test_add_task_records_ai_task_with_agent_name(project: Path) -> None:
    is_error, task = call(
        project,
        "add_task",
        {
            "title": "ログイン機能を作った",
            "summary": "- 認証APIを追加\n- テストを追加\n- READMEを更新",
            "status": "in_progress",
            "files": ["src\\auth.py"],
            "tags": ["auth"],
        },
    )

    assert not is_error
    assert task["display_id"] == "T-0001"
    assert task["source"] == "ai"
    assert task["agent"] == "claude-code"
    assert task["status"] == "in_progress"
    assert task["files"] == ["src/auth.py"]


def test_add_task_defaults_to_todo(project: Path) -> None:
    _, task = call(project, "add_task", {"title": "t", "summary": "- s"})

    assert task["status"] == "todo"


def test_add_task_rejects_long_title(project: Path) -> None:
    is_error, message = call(project, "add_task", {"title": "x" * 61, "summary": "- s"})

    assert is_error
    assert "60 characters" in message


def test_update_task_marks_done(project: Path) -> None:
    call(project, "add_task", {"title": "t", "summary": "- plan", "status": "in_progress"})

    is_error, task = call(
        project, "update_task", {"id": "T-0001", "status": "done", "summary": "- did it"}
    )

    assert not is_error
    assert task["status"] == "done"
    assert task["summary"] == "- did it"
    assert task["completed_at"] is not None


def test_update_task_accepts_number_id(project: Path) -> None:
    call(project, "add_task", {"title": "t", "summary": "- s"})

    is_error, task = call(project, "update_task", {"id": 1, "status": "done"})

    assert not is_error
    assert task["status"] == "done"


def test_update_task_without_changes_is_an_error(project: Path) -> None:
    call(project, "add_task", {"title": "t", "summary": "- s"})

    is_error, message = call(project, "update_task", {"id": "T-0001"})

    assert is_error
    assert "Nothing to update" in message


def test_update_missing_task_is_an_error(project: Path) -> None:
    is_error, message = call(project, "update_task", {"id": "T-0099", "status": "done"})

    assert is_error
    assert "T-0099 was not found" in message


def test_search_tasks_finds_japanese_keyword(project: Path) -> None:
    call(project, "add_task", {"title": "ユーザー認証", "summary": "- JWT", "status": "done"})
    call(project, "add_task", {"title": "デザイン", "summary": "- 色"})

    _, result = call(project, "search_tasks", {"query": "認証"})

    assert result["count"] == 1
    assert result["tasks"][0]["title"] == "ユーザー認証"


def test_search_tasks_filters_by_status(project: Path) -> None:
    call(project, "add_task", {"title": "認証 A", "summary": "-", "status": "done"})
    call(project, "add_task", {"title": "認証 B", "summary": "-", "status": "todo"})

    _, result = call(project, "search_tasks", {"query": "認証", "status": "todo"})

    assert [task["title"] for task in result["tasks"]] == ["認証 B"]


def test_list_tasks_returns_newest_first_and_respects_limit(project: Path) -> None:
    for number in range(3):
        call(project, "add_task", {"title": f"task {number}", "summary": "-"})

    _, result = call(project, "list_tasks", {"limit": 2})

    assert [task["title"] for task in result["tasks"]] == ["task 2", "task 1"]


def test_get_task_returns_details(project: Path) -> None:
    call(project, "add_task", {"title": "t", "summary": "- details", "tags": ["x"]})

    _, task = call(project, "get_task", {"id": "T-0001"})

    assert task["summary"] == "- details"
    assert task["tags"] == ["x"]


def test_get_task_with_invalid_id_is_an_error(project: Path) -> None:
    is_error, message = call(project, "get_task", {"id": "abc"})

    assert is_error
    assert "not a valid task ID" in message


def test_tools_explain_setup_when_project_is_not_initialized(tmp_path: Path) -> None:
    is_error, message = call(tmp_path, "list_tasks", {})

    assert is_error
    assert "donelog init" in message


def test_escaped_line_breaks_in_summary_become_real_lines(project: Path) -> None:
    _, task = call(project, "add_task", {"title": "t", "summary": r"- one\n- two"})

    assert task["summary"] == "- one\n- two"


def test_real_line_breaks_keep_escaped_text_as_is(project: Path) -> None:
    summary = "- use \\n in printf\n- done"

    _, task = call(project, "add_task", {"title": "t", "summary": summary})

    assert task["summary"] == summary


def test_add_task_requires_a_summary(project: Path) -> None:
    is_error, message = call(project, "add_task", {"title": "t", "summary": " "})

    assert is_error
    assert "Summary must not be empty" in message
