"""Check that donelog is set up and connected: `donelog doctor`.

Each check says what it found and, when something is wrong, how to fix it.
The checks only read, except that opening the task database creates it when it
is missing and brings an old one up to the current format, as every other
command does.
"""

import importlib.util
import os
import re
import sqlite3
import subprocess
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from donelog.api_backends import PROVIDERS
from donelog.backends import ClaudeCodeBackend
from donelog.config import ConfigError, config_path_for, load_config
from donelog.connect import SERVER_NAME, Finder, Runner, claude_project_dirs, output_tail
from donelog.process import check_batch_arguments, find_executable, is_batch_file, run_with_timeout
from donelog.project import (
    DONELOG_DIRNAME,
    db_path_for,
    find_project_root,
    has_claude_md_instructions,
)
from donelog.store import TaskStore, TaskStoreError

CLAUDE_CODE_URL = "https://docs.claude.com/en/docs/claude-code/overview"
CHECK_TIMEOUT_SECONDS = 30
REGISTER_FIX = "Run `donelog init --connect-claude` in this folder, then restart Claude Code."

ModuleFinder = Callable[[str], bool]


class CheckState(StrEnum):
    OK = "ok"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class Check:
    id: str  # stable for programs: project, database, config, api, claude_md, claude, connection
    state: CheckState
    message: str
    fix: str = ""
    action: str = ""  # what an editor can offer as a button: init, connect or install_claude

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "state": self.state.value,
            "message": self.message,
            "fix": self.fix,
            "action": self.action,
        }


CHECK_TITLES: Mapping[str, str] = {
    "project": "Project",
    "database": "Task database",
    "config": "AI search",
    "api": "AI API",
    "claude_md": "CLAUDE.md",
    "claude": "Claude Code",
    "connection": "Connection",
}


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def check_project(start: Path) -> tuple[Check, Path | None]:
    root = find_project_root(start)
    if root is None:
        message = f"donelog is not set up in {start} or any parent folder."
        fix = "Run `donelog init` here."
        return Check("project", CheckState.ERROR, message, fix, action="init"), None
    return Check("project", CheckState.OK, f"Using {root / DONELOG_DIRNAME}"), root


def check_database(root: Path) -> Check:
    path = db_path_for(root)
    try:
        with TaskStore.open(path) as store:
            total = store.count()
            unverified = store.count_unverified()
    except (TaskStoreError, sqlite3.Error) as error:
        return Check(
            "database",
            CheckState.ERROR,
            f"Could not read the task database: {error}",
            f"Keep a copy of {path}, then delete it and run `donelog init` "
            "to start a new task log.",
        )
    message = f"{_plural(total, 'task')} recorded."
    if unverified:
        message += f" {_plural(unverified, 'done task')} not checked by an AI yet."
    return Check("database", CheckState.OK, message)


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:  # the parent package of "google.genai" is missing
        return False


def check_config(root: Path, environ: Mapping[str, str], has_module: ModuleFinder) -> list[Check]:
    try:
        config = load_config(root)
    except ConfigError as error:
        fix = f"Fix the file, or delete {config_path_for(root)} and run `donelog init` again."
        return [Check("config", CheckState.ERROR, str(error), fix)]
    provider = PROVIDERS.get(config.ask_backend)
    if provider is None:
        return [Check("config", CheckState.OK, "`donelog ask` uses Claude Code (no extra cost).")]

    checks = [Check("config", CheckState.OK, f"`donelog ask` uses {provider.name} (pay per use).")]
    if not has_module(provider.package):
        checks.append(
            Check(
                "api",
                CheckState.WARNING,
                f"The {provider.package} package is not installed, "
                "so `donelog ask` cannot call the API.",
                "Run: uv tool install --reinstall donelog "
                "(with pip: pip install --force-reinstall donelog)",
            )
        )
    elif not environ.get(provider.key_env, "").strip():
        checks.append(
            Check(
                "api",
                CheckState.WARNING,
                f"{provider.key_env} is not set, so `donelog ask` cannot call the API.",
                f"Set the {provider.key_env} environment variable to your API key.",
            )
        )
    else:
        checks.append(
            Check(
                "api",
                CheckState.OK,
                f"The {provider.package} package and {provider.key_env} are ready.",
            )
        )
    return checks


def check_claude_md(root: Path) -> Check:
    if has_claude_md_instructions(root):
        return Check("claude_md", CheckState.OK, "CLAUDE.md tells Claude Code to record its work.")
    return Check(
        "claude_md",
        CheckState.WARNING,
        "CLAUDE.md has no donelog instructions, so Claude Code may not record its work.",
        "Run `donelog init` again and answer yes.",
        action="init",
    )


def check_claude(finder: Finder) -> tuple[Check, str | None]:
    claude = finder("claude")
    if claude is None:
        return (
            Check(
                "claude",
                CheckState.WARNING,
                "Claude Code (the `claude` command) was not found. donelog still works, "
                "but only Claude Code records tasks by itself.",
                f"Install Claude Code: {CLAUDE_CODE_URL}",
                action="install_claude",
            ),
            None,
        )
    return Check("claude", CheckState.OK, f"Found {claude}"), claude


class Registration(StrEnum):
    CONNECTED = "connected"
    FAILED = "failed"
    MISSING = "missing"
    UNKNOWN = "unknown"


def _registration(
    claude: str, folder: Path, runner: Runner, env: Mapping[str, str]
) -> tuple[Registration, str]:
    """Ask `claude mcp get donelog`, run in `folder`, whether donelog works there."""
    arguments = ["mcp", "get", SERVER_NAME]
    if is_batch_file(claude):
        check_batch_arguments(arguments)  # fixed words, so this always passes
    try:
        result = runner(
            [claude, *arguments], input="", timeout=CHECK_TIMEOUT_SECONDS, env=env, cwd=folder
        )
    except subprocess.TimeoutExpired:
        return Registration.UNKNOWN, "Claude Code did not answer in time."
    except OSError as error:
        return Registration.UNKNOWN, f"Could not start Claude Code: {error}"
    output = f"{result.stdout}\n{result.stderr}"
    if result.returncode != 0:
        if "no mcp server named" in output.lower():
            return Registration.MISSING, ""
        return Registration.UNKNOWN, output_tail(output) or "no output"
    status = _STATUS_LINE.search(output)
    if status and _FAILED_STATUS.search(status.group(1)):
        return Registration.FAILED, status.group(0).strip()
    return Registration.CONNECTED, ""


# Only the "Status:" line counts: the lines with the command and its arguments
# can contain any folder name, such as "failed-experiments".
_STATUS_LINE = re.compile(r"^\s*status:(.*)$", re.IGNORECASE | re.MULTILINE)
_FAILED_STATUS = re.compile(r"✘|✗|fail", re.IGNORECASE)


def _names(folders: Sequence[Path]) -> str:
    return " and ".join(f'"{folder}"' for folder in folders)


def check_connection(
    root: Path, claude: str, runner: Runner, env: Mapping[str, str], *, windows: bool
) -> Check:
    folders = claude_project_dirs(root, windows=windows)
    # Each answer takes a few seconds, so all spellings are asked at once.
    with ThreadPoolExecutor(max_workers=len(folders)) as pool:
        answers = list(pool.map(lambda folder: _registration(claude, folder, runner, env), folders))
    results = [
        (folder, state, detail) for folder, (state, detail) in zip(folders, answers, strict=True)
    ]

    failed = [detail for _, state, detail in results if state is Registration.FAILED]
    if failed:
        return Check(
            "connection",
            CheckState.ERROR,
            f"Claude Code has donelog registered, but could not start it. {failed[0]}",
            "Remove the old entry with `claude mcp remove donelog -s local`, "
            "then run `donelog init --connect-claude` and restart Claude Code.",
        )
    unknown = [detail for _, state, detail in results if state is Registration.UNKNOWN]
    if unknown:
        return Check(
            "connection",
            CheckState.WARNING,
            f"Could not ask Claude Code about donelog: {unknown[0]}",
            "Run `claude mcp list` in this folder to see the connection.",
        )
    missing = [folder for folder, state, _ in results if state is Registration.MISSING]
    if len(missing) == len(results):
        return Check(
            "connection",
            CheckState.ERROR,
            "donelog is not connected to Claude Code in this folder, "
            "so Claude Code cannot record tasks.",
            REGISTER_FIX,
            action="connect",
        )
    if missing:
        connected = [folder for folder, state, _ in results if state is Registration.CONNECTED]
        return Check(
            "connection",
            CheckState.WARNING,
            f"Claude Code knows donelog in {_names(connected)} but not in {_names(missing)}. "
            "On Windows it treats these spellings as different folders (VS Code uses the "
            "small drive letter), so some Claude Code sessions cannot record tasks.",
            REGISTER_FIX,
            action="connect",
        )
    return Check("connection", CheckState.OK, "Claude Code can reach donelog in this folder.")


def run_checks(
    start: Path,
    *,
    finder: Finder = find_executable,
    runner: Runner = run_with_timeout,
    environ: Mapping[str, str] | None = None,
    claude_env: Mapping[str, str] | None = None,
    has_module: ModuleFinder = _has_module,
    windows: bool = os.name == "nt",
) -> list[Check]:
    """Run every check, in the order a person would fix them."""
    project, root = check_project(start)
    checks = [project]
    if root is not None:
        checks.append(check_database(root))
        checks.extend(check_config(root, os.environ if environ is None else environ, has_module))
        checks.append(check_claude_md(root))
    claude_check, claude = check_claude(finder)
    checks.append(claude_check)
    if root is not None and claude is not None:
        env = ClaudeCodeBackend.child_environment() if claude_env is None else claude_env
        checks.append(check_connection(root, claude, runner, env, windows=windows))
    return checks
