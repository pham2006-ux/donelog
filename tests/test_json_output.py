"""`--json` output: one line of JSON per command, read by the VS Code extension."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from conftest import InvokeCli
from typer.testing import Result

from donelog.ask import AskError
from donelog.config import Backend, Config
from donelog.connect import ConnectResult, ConnectStatus


def parse(result: Result) -> dict[str, Any]:
    lines = result.stdout.strip().splitlines()
    assert len(lines) == 1, result.stdout  # exactly one JSON line, no extra text
    return json.loads(lines[0])


def ok_data(result: Result) -> dict[str, Any]:
    assert result.exit_code == 0, result.output
    payload = parse(result)
    assert payload["ok"] is True
    return payload["data"]


def error_code(result: Result) -> str:
    assert result.exit_code == 1
    payload = parse(result)
    assert payload["ok"] is False
    assert payload["error"]["message"]
    return payload["error"]["code"]


# --- reading -------------------------------------------------------------------


def test_list_json_returns_tasks_newest_first(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "認証を作る")
    cli("add", "Write docs", "--status", "done")

    data = ok_data(cli("list", "--json"))

    assert data["count"] == 2
    assert data["truncated"] is False
    assert [task["display_id"] for task in data["tasks"]] == ["T-0002", "T-0001"]
    assert data["tasks"][1]["title"] == "認証を作る"


def test_list_json_keeps_japanese_readable(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "認証を作る")

    assert "認証を作る" in cli("list", "--json").stdout


def test_list_json_says_when_more_tasks_exist(initialized: Path, cli: InvokeCli) -> None:
    for number in range(3):
        cli("add", f"task {number}")

    data = ok_data(cli("list", "--json", "--limit", "2"))

    assert data["count"] == 2
    assert data["truncated"] is True


def test_list_json_empty(initialized: Path, cli: InvokeCli) -> None:
    data = ok_data(cli("list", "--json"))

    assert data == {"count": 0, "truncated": False, "tasks": []}


def test_search_json_filters_by_keyword_and_status(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "ログイン画面", "--status", "done")
    cli("add", "ログインのテスト")
    cli("add", "README")

    data = ok_data(cli("search", "ログイン", "--status", "done", "--json"))

    assert [task["title"] for task in data["tasks"]] == ["ログイン画面"]


def test_show_json_returns_every_field(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Login", "-m", "- added auth", "-f", "src/auth.py", "-t", "auth")

    task = ok_data(cli("show", "T-0001", "--json"))

    assert task["display_id"] == "T-0001"
    assert task["summary"] == "- added auth"
    assert task["files"] == ["src/auth.py"]
    assert task["tags"] == ["auth"]
    assert task["source"] == "human"
    assert task["status"] == "todo"


# --- writing -------------------------------------------------------------------


def test_add_json_returns_the_new_task(initialized: Path, cli: InvokeCli) -> None:
    task = ok_data(cli("add", "Fix bug", "--status", "in_progress", "--json"))

    assert task["display_id"] == "T-0001"
    assert task["status"] == "in_progress"


def test_done_json_reports_whether_it_was_already_done(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug")

    first = ok_data(cli("done", "1", "--json"))
    second = ok_data(cli("done", "1", "--json"))

    assert first["already_done"] is False
    assert first["task"]["status"] == "done"
    assert first["task"]["completed_at"]
    assert second["already_done"] is True


def test_status_json_reports_whether_it_changed(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug", "--status", "done")

    first = ok_data(cli("status", "1", "todo", "--json"))
    second = ok_data(cli("status", "1", "todo", "--json"))

    assert first["changed"] is True
    assert first["task"]["status"] == "todo"
    assert first["task"]["completed_at"] is None
    assert second["changed"] is False


def test_status_json_error_for_unknown_task(initialized: Path, cli: InvokeCli) -> None:
    assert error_code(cli("status", "T-0042", "done", "--json")) == "not_found"


def test_export_json_writes_the_file_and_reports_it(initialized: Path, cli: InvokeCli) -> None:
    cli("add", "Fix bug")
    target = initialized / "out" / "log.md"
    target.parent.mkdir()

    data = ok_data(cli("export", "-o", str(target), "--json"))

    assert Path(data["path"]) == target.resolve()
    assert data["count"] == 1
    assert data["format"] == "md"
    assert "Fix bug" in target.read_text(encoding="utf-8")


# --- errors --------------------------------------------------------------------


def test_json_error_when_not_initialized(project: Path, cli: InvokeCli) -> None:
    assert error_code(cli("list", "--json")) == "not_initialized"


def test_json_error_for_unknown_task(initialized: Path, cli: InvokeCli) -> None:
    assert error_code(cli("show", "T-0042", "--json")) == "not_found"


@pytest.mark.parametrize("bad_id", ["abc", "0"])
def test_json_error_for_bad_task_id(initialized: Path, cli: InvokeCli, bad_id: str) -> None:
    assert error_code(cli("done", bad_id, "--json")) == "invalid"


def test_json_error_for_too_long_title(initialized: Path, cli: InvokeCli) -> None:
    assert error_code(cli("add", "x" * 61, "--json")) == "invalid"


def test_export_json_needs_an_output_file(initialized: Path, cli: InvokeCli) -> None:
    assert error_code(cli("export", "--json")) == "invalid"


def test_export_json_reports_write_errors(initialized: Path, cli: InvokeCli) -> None:
    folder = initialized / "a-folder"
    folder.mkdir()

    assert error_code(cli("export", "-o", str(folder), "--json")) == "io"


# --- init ----------------------------------------------------------------------


def test_init_json_never_asks_and_skips_claude_md_without_yes(
    project: Path, cli: InvokeCli
) -> None:
    data = ok_data(cli("init", "--json"))

    assert data["created_dir"] is True
    assert data["created_config"] is True
    assert data["gitignore_updated"] is True
    assert data["claude_md"] == "skipped"
    assert data["claude"] is None
    assert "mcp add --scope local donelog --" in data["register_command"]
    assert not (project / "CLAUDE.md").exists()


def test_init_json_with_yes_adds_claude_md_then_reports_already(
    project: Path, cli: InvokeCli
) -> None:
    first = ok_data(cli("init", "--yes", "--json"))
    second = ok_data(cli("init", "--json"))

    assert first["claude_md"] == "added"
    assert second["claude_md"] == "already"
    assert second["created_dir"] is False


def test_init_connect_claude_registers_in_the_project_folder(
    project: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[Path, list[str]]] = []

    def fake_register(root: Path, server_args: list[str]) -> ConnectResult:
        calls.append((root, list(server_args)))
        return ConnectResult(ConnectStatus.REGISTERED, "Registered donelog with Claude Code.")

    monkeypatch.setattr("donelog.cli.register_with_claude_code", fake_register)

    data = ok_data(cli("init", "--yes", "--connect-claude", "--json"))

    assert data["claude"] == {
        "status": "registered",
        "message": "Registered donelog with Claude Code.",
    }
    ((root, server_args),) = calls
    assert root == project
    assert server_args[-1] == "mcp"


def test_init_connect_claude_text_mode_shows_manual_command_on_failure(
    project: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "donelog.cli.register_with_claude_code",
        lambda root, args: ConnectResult(ConnectStatus.CLAUDE_NOT_FOUND, "claude not found"),
    )

    result = cli("init", "--yes", "--connect-claude")

    assert result.exit_code == 0, result.output
    assert "claude not found" in result.output
    assert "claude mcp add --scope local donelog --" in result.output


def test_init_connect_claude_text_mode_success(
    project: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "donelog.cli.register_with_claude_code",
        lambda root, args: ConnectResult(ConnectStatus.ALREADY_REGISTERED, "already registered"),
    )

    result = cli("init", "--yes", "--connect-claude")

    assert "already registered" in result.output
    assert "Restart Claude Code" in result.output
    assert "Run this once" not in result.output


# --- ask -----------------------------------------------------------------------


class FakeBackend:
    def __init__(self, reply: Mapping[str, Any] | None = None, error: str = "") -> None:
        self.reply = reply or {}
        self.error = error

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        if self.error:
            raise AskError(self.error)
        return self.reply


def use_backend(monkeypatch: pytest.MonkeyPatch, backend: FakeBackend) -> None:
    def fake_make_backend(config: Config, override: Backend | None = None) -> FakeBackend:
        return backend

    monkeypatch.setattr("donelog.cli.make_backend", fake_make_backend)


def test_ask_json_returns_verdict_label_and_evidence(
    initialized: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli("add", "ログイン機能", "--status", "done")
    use_backend(
        monkeypatch,
        FakeBackend({"verdict": "done", "task_ids": ["T-0001", "T-0099"], "explanation": "完了"}),
    )

    data = ok_data(cli("ask", "ログインは終わった？", "--json"))

    assert data["verdict"] == "done"
    assert data["label"] == "Done"
    assert data["explanation"] == "完了"
    assert [task["display_id"] for task in data["tasks"]] == ["T-0001"]
    assert data["dropped_ids"] == ["T-0099"]


def test_ask_json_reports_ai_errors(
    initialized: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli("add", "Login")
    use_backend(monkeypatch, FakeBackend(error="Claude Code was not found."))

    assert error_code(cli("ask", "done?", "--json")) == "ask_failed"


def test_ask_json_when_not_initialized(project: Path, cli: InvokeCli) -> None:
    assert error_code(cli("ask", "done?", "--json")) == "not_initialized"


def test_ask_json_reports_broken_config(initialized: Path, cli: InvokeCli) -> None:
    (initialized / ".donelog" / "config.json").write_text("{broken", encoding="utf-8")

    assert error_code(cli("ask", "done?", "--json")) == "config"
