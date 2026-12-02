"""Connect donelog to Claude Code by registering its MCP server.

`claude mcp add --scope local` stores the server for the folder it runs in, so
the command is always run inside the project folder.
"""

import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from donelog.backends import ClaudeCodeBackend
from donelog.process import (
    check_batch_arguments,
    find_executable,
    is_batch_file,
    run_with_timeout,
)

SERVER_NAME = "donelog"
REGISTER_TIMEOUT_SECONDS = 60

Runner = Callable[..., subprocess.CompletedProcess[str]]
Finder = Callable[[str], str | None]


class ConnectStatus(StrEnum):
    REGISTERED = "registered"
    ALREADY_REGISTERED = "already_registered"
    CLAUDE_NOT_FOUND = "claude_not_found"
    FAILED = "failed"


@dataclass(frozen=True)
class ConnectResult:
    status: ConnectStatus
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"status": self.status.value, "message": self.message}


def mcp_server_args(finder: Finder = find_executable) -> list[str]:
    """The command Claude Code should run to start the donelog MCP server.

    A globally installed `donelog` (e.g. `uv tool install`) is used by its full
    path, so it does not depend on PATH or the current folder. A development
    copy run with `uv run` lives inside its own virtual environment, so Claude
    Code is pointed at that environment's Python instead.
    """
    found = finder("donelog")
    if found and not Path(found).resolve().is_relative_to(Path(sys.prefix).resolve()):
        return [found, "mcp"]
    return [sys.executable, "-m", "donelog", "mcp"]


def format_command(args: Sequence[str]) -> str:
    """Join arguments into one line that can be pasted into this OS's shell."""
    if os.name == "nt":
        return subprocess.list2cmdline(list(args))
    return shlex.join(args)


def register_command(server_args: Sequence[str]) -> list[str]:
    """The `claude mcp add` arguments (without the `claude` executable itself)."""
    return ["mcp", "add", "--scope", "local", SERVER_NAME, "--", *server_args]


_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _tail(text: str, limit: int = 300) -> str:
    """The end of a program's output, without colors or control characters."""
    text = _CONTROL.sub("", _ANSI_ESCAPE.sub("", text)).strip()
    return text if len(text) <= limit else "..." + text[-limit:]


def register_with_claude_code(
    project_root: Path,
    server_args: Sequence[str],
    *,
    runner: Runner = run_with_timeout,
    finder: Finder = find_executable,
    env: Mapping[str, str] | None = None,
) -> ConnectResult:
    """Run `claude mcp add` in `project_root` and describe what happened."""
    claude = finder("claude")
    if claude is None:
        return ConnectResult(
            ConnectStatus.CLAUDE_NOT_FOUND,
            "Claude Code (the `claude` command) was not found on PATH.",
        )
    arguments = register_command(server_args)
    if is_batch_file(claude):
        try:
            check_batch_arguments(arguments)
        except ValueError as error:
            return ConnectResult(
                ConnectStatus.FAILED,
                f"Could not run Claude Code safely: {error}. Run the command yourself.",
            )
    try:
        result = runner(
            [claude, *arguments],
            input="",
            timeout=REGISTER_TIMEOUT_SECONDS,
            env=env if env is not None else ClaudeCodeBackend.child_environment(),
            cwd=project_root,
        )
    except subprocess.TimeoutExpired:
        return ConnectResult(ConnectStatus.FAILED, "Claude Code did not answer in time.")
    except OSError as error:
        return ConnectResult(ConnectStatus.FAILED, f"Could not start Claude Code: {error}")

    output = f"{result.stdout}\n{result.stderr}"
    if result.returncode == 0:
        return ConnectResult(ConnectStatus.REGISTERED, "Registered donelog with Claude Code.")
    if "already exists" in output.lower():
        return ConnectResult(
            ConnectStatus.ALREADY_REGISTERED,
            "donelog is already registered with Claude Code for this folder.",
        )
    return ConnectResult(
        ConnectStatus.FAILED,
        f"Claude Code could not register donelog: {_tail(output) or 'no output'}",
    )
