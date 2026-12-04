import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from conftest import InvokeCli

from donelog import cli as cli_module
from donelog.doctor import Check, CheckState, run_checks

CONNECTED = (0, "donelog:\n  Scope: Local config\n  Status: ✔ Connected\n")
MISSING = (1, 'No MCP server named "donelog". Configured servers: other')
FAILED = (0, "donelog:\n  Status: ✘ Failed to connect\n")


class FakeClaude:
    """Answers `claude mcp get donelog` with one result per call."""

    def __init__(self, *results: tuple[int, str]) -> None:
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append({"command": command, **kwargs})
        returncode, stdout = self.results.pop(0)
        return subprocess.CompletedProcess(command, returncode, stdout, "")


def claude_at(path: str | None) -> Any:
    return lambda name: path if name == "claude" else None


def by_id(checks: list[Check]) -> dict[str, Check]:
    return {check.id: check for check in checks}


def check(start: Path, runner: Any = None, **options: Any) -> dict[str, Check]:
    defaults: dict[str, Any] = {
        "finder": claude_at("/usr/bin/claude"),
        "runner": runner or FakeClaude(CONNECTED),
        "environ": {},
        "claude_env": {},
        "has_module": lambda name: True,
        "windows": False,
    }
    return by_id(run_checks(start, **{**defaults, **options}))


# --- the project and its files ------------------------------------------------


def test_a_folder_without_donelog_says_how_to_start(project: Path) -> None:
    checks = check(project)

    assert checks["project"].state is CheckState.ERROR
    assert "donelog init" in checks["project"].fix
    assert checks["project"].action == "init"
    assert "connection" not in checks  # nothing to connect yet
    assert checks["claude"].state is CheckState.OK


def test_a_set_up_project_passes_every_check(initialized: Path) -> None:
    runner = FakeClaude(CONNECTED)

    checks = check(initialized, runner)

    assert {item.id: item.state for item in checks.values()} == {
        "project": CheckState.OK,
        "database": CheckState.OK,
        "config": CheckState.OK,
        "claude_md": CheckState.OK,
        "claude": CheckState.OK,
        "connection": CheckState.OK,
    }
    (call,) = runner.calls
    assert call["command"] == ["/usr/bin/claude", "mcp", "get", "donelog"]
    assert call["cwd"] == initialized


def test_the_database_check_counts_tasks_and_unchecked_done_tasks(
    initialized: Path, cli: InvokeCli
) -> None:
    cli("add", "open")
    cli("add", "finished", "--status", "done")

    message = check(initialized)["database"].message

    assert message == "2 tasks recorded. 1 done task not checked by an AI yet."


def test_missing_claude_md_instructions_are_a_warning(project: Path, cli: InvokeCli) -> None:
    cli("init", "--json")  # JSON mode never adds the instructions without --yes

    claude_md = check(project)["claude_md"]

    assert claude_md.state is CheckState.WARNING
    assert "donelog init" in claude_md.fix


def test_a_broken_config_file_is_an_error(initialized: Path) -> None:
    (initialized / ".donelog" / "config.json").write_text("{not json", encoding="utf-8")

    config = check(initialized)["config"]

    assert config.state is CheckState.ERROR
    assert "config.json" in config.fix


def use_api_backend(root: Path) -> None:
    (root / ".donelog" / "config.json").write_text(
        json.dumps({"ask_backend": "anthropic-api", "model": None}), encoding="utf-8"
    )


def test_the_api_backend_needs_the_package(initialized: Path) -> None:
    use_api_backend(initialized)

    api = check(initialized, has_module=lambda name: False)["api"]

    assert api.state is CheckState.WARNING
    assert "uv tool install --reinstall donelog" in api.fix


def test_the_api_backend_needs_the_key_but_never_shows_it(initialized: Path) -> None:
    use_api_backend(initialized)

    missing = check(initialized)["api"]
    ready = check(initialized, environ={"DONELOG_ANTHROPIC_API_KEY": "sk-ant-secret"})["api"]

    assert missing.state is CheckState.WARNING
    assert "DONELOG_ANTHROPIC_API_KEY" in missing.message
    assert ready.state is CheckState.OK
    assert "sk-ant-secret" not in ready.message


@pytest.mark.parametrize(
    ("backend", "package", "key_env"),
    [
        ("openai-api", "openai", "DONELOG_OPENAI_API_KEY"),
        ("gemini-api", "google.genai", "DONELOG_GEMINI_API_KEY"),
    ],
)
def test_openai_and_gemini_are_checked_with_their_own_package_and_key(
    initialized: Path, backend: str, package: str, key_env: str
) -> None:
    (initialized / ".donelog" / "config.json").write_text(
        json.dumps({"ask_backend": backend, "model": None}), encoding="utf-8"
    )
    asked: list[str] = []

    def has_module(name: str) -> bool:
        asked.append(name)
        return True

    missing = check(initialized, has_module=has_module)["api"]
    ready = check(initialized, environ={key_env: "secret-value"})["api"]

    assert package in asked
    assert missing.state is CheckState.WARNING
    assert key_env in missing.message
    assert ready.state is CheckState.OK
    assert "secret-value" not in ready.message


# --- Claude Code and the connection --------------------------------------------


def test_without_claude_code_the_connection_is_not_checked(initialized: Path) -> None:
    runner = FakeClaude()

    checks = check(initialized, runner, finder=claude_at(None))

    assert checks["claude"].state is CheckState.WARNING
    assert "connection" not in checks
    assert runner.calls == []


def test_an_unregistered_folder_is_an_error(initialized: Path) -> None:
    connection = check(initialized, FakeClaude(MISSING))["connection"]

    assert connection.state is CheckState.ERROR
    assert "donelog init --connect-claude" in connection.fix
    assert connection.action == "connect"


def test_a_registration_that_cannot_start_is_an_error(initialized: Path) -> None:
    connection = check(initialized, FakeClaude(FAILED))["connection"]

    assert connection.state is CheckState.ERROR
    assert "claude mcp remove donelog" in connection.fix
    assert connection.action == ""  # init cannot replace an old entry


def test_a_folder_name_with_failed_in_it_is_not_a_failure(initialized: Path) -> None:
    output = (
        "donelog:\n  Status: ✔ Connected\n  Command: /home/me/failed-experiments/.venv/bin/python\n"
        "  Args: -m donelog mcp --project-dir /home/me/failed-experiments\n"
    )

    connection = check(initialized, FakeClaude((0, output)))["connection"]

    assert connection.state is CheckState.OK


class ByFolder(FakeClaude):
    """Answers by the folder Claude Code runs in (the spellings are asked at the same time)."""

    def __init__(self, answers: dict[str, tuple[int, str]]) -> None:
        super().__init__()
        self.answers = answers

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append({"command": command, **kwargs})
        returncode, stdout = self.answers[str(kwargs["cwd"])]
        return subprocess.CompletedProcess(command, returncode, stdout, "")


def test_on_windows_a_missing_spelling_is_a_warning(initialized: Path) -> None:
    root = str(initialized)
    if len(root) < 2 or root[1] != ":":
        pytest.skip("needs a Windows-style path")
    upper, lower = root[0].upper() + root[1:], root[0].lower() + root[1:]
    runner = ByFolder({upper: CONNECTED, lower: MISSING})

    connection = check(initialized, runner, windows=True)["connection"]

    assert connection.state is CheckState.WARNING
    assert "drive letter" in connection.message
    assert f'not in "{lower}"' in connection.message
    assert len(runner.calls) == 2


def test_claude_code_that_does_not_answer_is_a_warning(initialized: Path) -> None:
    def slow(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, 60)

    connection = check(initialized, slow)["connection"]

    assert connection.state is CheckState.WARNING
    assert "did not answer" in connection.message


def test_other_claude_code_errors_are_a_warning_with_the_output(initialized: Path) -> None:
    connection = check(initialized, FakeClaude((2, "\x1b[31msomething broke\x1b[0m")))["connection"]

    assert connection.state is CheckState.WARNING
    assert "something broke" in connection.message
    assert "\x1b" not in connection.message


# --- the command ------------------------------------------------------------------


@pytest.fixture
def no_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run `donelog doctor` as if Claude Code were not installed."""
    real = cli_module.run_checks
    monkeypatch.setattr(cli_module, "run_checks", lambda start: real(start, finder=claude_at(None)))


def test_doctor_prints_each_check_with_a_fix_and_a_summary(
    project: Path, cli: InvokeCli, no_claude: None
) -> None:
    result = cli("doctor")

    assert result.exit_code == 1  # a problem was found
    assert "✗ Project" in result.output
    assert "→ Run `donelog init` here." in result.output
    assert "! Claude Code" in result.output
    assert "1 problem found." in result.output


def test_doctor_exits_with_zero_when_there_are_only_warnings(
    initialized: Path, cli: InvokeCli, no_claude: None
) -> None:
    result = cli("doctor")

    assert result.exit_code == 0
    assert "donelog works, with 1 warning above." in result.output


def test_doctor_json_lists_the_checks(initialized: Path, cli: InvokeCli, no_claude: None) -> None:
    result = cli("doctor", "--json")

    data = json.loads(result.output)["data"]
    assert data["errors"] == 0
    assert data["warnings"] == 1
    assert [item["id"] for item in data["checks"]] == [
        "project",
        "database",
        "config",
        "claude_md",
        "claude",
    ]
    assert set(data["checks"][0]) == {"id", "state", "message", "fix", "action"}
    assert data["checks"][-1]["action"] == "install_claude"
