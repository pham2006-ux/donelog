"""Find and run external commands safely on Windows, macOS and Linux."""

import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

_DEFAULT_PATHEXT = ".COM;.EXE;.BAT;.CMD"
# Characters that cmd.exe treats specially when it runs a .cmd/.bat file.
_CMD_SPECIAL = re.compile(r"[&|<>^%!()\r\n]")


def find_executable(name: str) -> str | None:
    """Find `name` on PATH, but never in the current folder.

    On Windows, `shutil.which` looks in the current folder first. Running a
    command inside an untrusted repository could then start a `claude.bat`
    that the repository ships. Relative PATH entries are skipped for the same
    reason.
    """
    try:
        current = Path.cwd().resolve()
    except OSError:
        current = None
    extensions = (
        [ext.strip() for ext in os.environ.get("PATHEXT", _DEFAULT_PATHEXT).split(";") if ext]
        if os.name == "nt"
        else [""]
    )
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry.strip().strip('"'))
        if not entry.strip() or not folder.is_absolute():
            continue
        try:
            if folder.resolve() == current:
                continue
        except OSError:
            continue
        for extension in extensions:
            candidate = folder / f"{name}{extension}"
            if candidate.is_file() and (os.name == "nt" or os.access(candidate, os.X_OK)):
                return str(candidate)
    return None


def is_batch_file(executable: str) -> bool:
    return Path(executable).suffix.lower() in (".cmd", ".bat")


def check_batch_arguments(arguments: list[str]) -> None:
    """Refuse arguments that cmd.exe could misread when running a .cmd/.bat file."""
    for argument in arguments:
        if _CMD_SPECIAL.search(argument):
            raise ValueError(f"Unsafe argument for a batch file: {argument!r}")


def _kill_tree(process: subprocess.Popen[str]) -> None:
    """Stop the process and everything it started (e.g. node.exe under claude.cmd)."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    process.kill()


def run_with_timeout(
    command: list[str],
    *,
    input: str,
    timeout: float,
    env: Mapping[str, str],
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a command, send `input` on stdin, and collect its UTF-8 output.

    Unlike `subprocess.run`, a timeout also stops child processes. On Windows,
    `subprocess.run` only stops the direct child and can then wait forever for
    a grandchild that still holds the output pipes.
    """
    with subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=dict(env),
        cwd=cwd,
    ) as process:
        try:
            stdout, stderr = process.communicate(input=input, timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(process)
            try:
                process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
