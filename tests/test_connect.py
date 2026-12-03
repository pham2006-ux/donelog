import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from donelog.connect import (
    ConnectStatus,
    claude_project_dirs,
    format_command,
    mcp_server_args,
    register_command,
    register_with_claude_code,
)

SERVER_ARGS = ["/opt/bin/donelog", "mcp"]


class FakeRunner:
    """Stands in for `run_with_timeout` and remembers how it was called."""

    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.result = (returncode, stdout, stderr)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append({"command": command, **kwargs})
        returncode, stdout, stderr = self.result
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)


def found(path: str) -> Callable[[str], str | None]:
    return lambda name: path if name == "claude" else None


# --- the MCP server command ----------------------------------------------------


def test_server_args_use_a_global_install_by_full_path(tmp_path: Path) -> None:
    installed = str(tmp_path / "bin" / "donelog")

    assert mcp_server_args(lambda name: installed) == [installed, "mcp"]


def test_server_args_fall_back_to_this_python_when_not_installed() -> None:
    assert mcp_server_args(lambda name: None) == [sys.executable, "-m", "donelog", "mcp"]


def test_server_args_ignore_the_copy_inside_this_environment() -> None:
    inside = str(Path(sys.prefix) / "bin" / "donelog")

    assert mcp_server_args(lambda name: inside) == [sys.executable, "-m", "donelog", "mcp"]


def test_format_command_quotes_paths_with_spaces() -> None:
    line = format_command(["claude", "mcp", "add", "donelog", "--", "/my tools/python", "-m"])

    quoted = '"/my tools/python"' if os.name == "nt" else "'/my tools/python'"
    assert quoted in line
    assert line.startswith("claude mcp add donelog --")


def test_register_command_uses_local_scope() -> None:
    assert register_command(SERVER_ARGS) == [
        "mcp",
        "add",
        "--scope",
        "local",
        "donelog",
        "--",
        "/opt/bin/donelog",
        "mcp",
    ]


# --- running `claude mcp add` --------------------------------------------------


def test_register_runs_claude_in_the_project_folder(tmp_path: Path) -> None:
    runner = FakeRunner()

    result = register_with_claude_code(
        tmp_path,
        SERVER_ARGS,
        runner=runner,
        finder=found("/usr/bin/claude"),
        env={},
        windows=False,
    )

    assert result.status is ConnectStatus.REGISTERED
    (call,) = runner.calls
    assert call["command"] == ["/usr/bin/claude", *register_command(SERVER_ARGS)]
    assert call["cwd"] == tmp_path
    assert call["timeout"] > 0


class SequenceRunner(FakeRunner):
    """Gives a different result on each call."""

    def __init__(self, *results: tuple[int, str]) -> None:
        super().__init__()
        self.results = list(results)

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append({"command": command, **kwargs})
        returncode, stderr = self.results.pop(0)
        return subprocess.CompletedProcess(command, returncode, "", stderr)


ALREADY = (1, "MCP server donelog already exists in local config")


def test_windows_drive_letters_are_two_folders_for_claude_code() -> None:
    upper, lower = Path("C:/work/app"), Path("c:/work/app")

    assert [str(p) for p in claude_project_dirs(upper, windows=True)] == [str(upper), str(lower)]
    assert [str(p) for p in claude_project_dirs(lower, windows=True)] == [str(upper), str(lower)]
    assert claude_project_dirs(upper, windows=False) == [upper]
    assert claude_project_dirs(Path("/work/app"), windows=True) == [Path("/work/app")]


def test_register_on_windows_covers_both_drive_letter_spellings() -> None:
    runner = FakeRunner()

    result = register_with_claude_code(
        Path("c:/work/app"),
        SERVER_ARGS,
        runner=runner,
        finder=found("C:/bin/claude.exe"),
        env={},
        windows=True,
    )

    assert result.status is ConnectStatus.REGISTERED
    assert [str(call["cwd"]) for call in runner.calls] == [
        str(Path("C:/work/app")),
        str(Path("c:/work/app")),
    ]


def test_register_on_windows_adds_the_missing_spelling() -> None:
    runner = SequenceRunner(ALREADY, (0, ""))

    result = register_with_claude_code(
        Path("C:/work/app"),
        SERVER_ARGS,
        runner=runner,
        finder=found("claude"),
        env={},
        windows=True,
    )

    assert result.status is ConnectStatus.REGISTERED


def test_register_on_windows_is_already_done_only_when_both_exist() -> None:
    runner = SequenceRunner(ALREADY, ALREADY)

    result = register_with_claude_code(
        Path("C:/work/app"),
        SERVER_ARGS,
        runner=runner,
        finder=found("claude"),
        env={},
        windows=True,
    )

    assert result.status is ConnectStatus.ALREADY_REGISTERED


def test_register_on_windows_reports_a_failure_of_either_spelling() -> None:
    runner = SequenceRunner((0, ""), (1, "Invalid scope"))

    result = register_with_claude_code(
        Path("C:/work/app"),
        SERVER_ARGS,
        runner=runner,
        finder=found("claude"),
        env={},
        windows=True,
    )

    assert result.status is ConnectStatus.FAILED
    assert "Invalid scope" in result.message
    assert f'for "{Path("c:/work/app")}"' in result.message
    assert "the other spelling of this folder worked" in result.message


def test_register_on_windows_reports_a_plain_failure_when_both_fail() -> None:
    runner = SequenceRunner((1, "Invalid scope"), (1, "Invalid scope"))

    result = register_with_claude_code(
        Path("C:/work/app"),
        SERVER_ARGS,
        runner=runner,
        finder=found("claude"),
        env={},
        windows=True,
    )

    assert result.status is ConnectStatus.FAILED
    assert "other spelling" not in result.message


def test_register_when_claude_is_missing(tmp_path: Path) -> None:
    runner = FakeRunner()

    result = register_with_claude_code(
        tmp_path, SERVER_ARGS, runner=runner, finder=lambda name: None
    )

    assert result.status is ConnectStatus.CLAUDE_NOT_FOUND
    assert runner.calls == []


def test_register_treats_an_existing_entry_as_connected(tmp_path: Path) -> None:
    runner = FakeRunner(1, stderr="MCP server donelog already exists in local config")

    result = register_with_claude_code(
        tmp_path, SERVER_ARGS, runner=runner, finder=found("/usr/bin/claude"), env={}
    )

    assert result.status is ConnectStatus.ALREADY_REGISTERED


def test_register_reports_other_failures_with_the_output(tmp_path: Path) -> None:
    runner = FakeRunner(1, stderr="Invalid scope")

    result = register_with_claude_code(
        tmp_path, SERVER_ARGS, runner=runner, finder=found("/usr/bin/claude"), env={}
    )

    assert result.status is ConnectStatus.FAILED
    assert "Invalid scope" in result.message


def test_register_failure_message_has_no_terminal_codes(tmp_path: Path) -> None:
    runner = FakeRunner(1, stderr="\x1b[31mError:\x1b[0m bad\x07 thing")

    result = register_with_claude_code(
        tmp_path, SERVER_ARGS, runner=runner, finder=found("/usr/bin/claude"), env={}
    )

    assert "Error: bad thing" in result.message
    assert "\x1b" not in result.message


def test_register_reports_a_timeout(tmp_path: Path) -> None:
    def slow(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, 60)

    result = register_with_claude_code(
        tmp_path, SERVER_ARGS, runner=slow, finder=found("/usr/bin/claude"), env={}
    )

    assert result.status is ConnectStatus.FAILED
    assert "in time" in result.message


def test_register_reports_a_start_error(tmp_path: Path) -> None:
    def broken(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise PermissionError("access denied")

    result = register_with_claude_code(
        tmp_path, SERVER_ARGS, runner=broken, finder=found("/usr/bin/claude"), env={}
    )

    assert result.status is ConnectStatus.FAILED
    assert "access denied" in result.message


def test_register_refuses_unsafe_paths_for_a_batch_file(tmp_path: Path) -> None:
    runner = FakeRunner()
    unsafe = [r"C:\Program Files (x86)\donelog\donelog.exe", "mcp"]

    result = register_with_claude_code(
        tmp_path, unsafe, runner=runner, finder=found(r"C:\npm\claude.CMD"), env={}
    )

    assert result.status is ConnectStatus.FAILED
    assert runner.calls == []


def test_register_hides_api_keys_from_claude_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("DONELOG_ANTHROPIC_API_KEY", "sk-donelog")
    runner = FakeRunner()

    register_with_claude_code(tmp_path, SERVER_ARGS, runner=runner, finder=found("/usr/bin/claude"))

    env = runner.calls[0]["env"]
    assert "ANTHROPIC_API_KEY" not in env
    assert "DONELOG_ANTHROPIC_API_KEY" not in env
