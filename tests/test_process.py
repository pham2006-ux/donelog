import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from donelog.process import (
    check_batch_arguments,
    find_executable,
    is_batch_file,
    run_with_timeout,
)

EXTENSION = ".cmd" if os.name == "nt" else ""


def make_fake_command(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}{EXTENSION}"
    path.write_text("@echo off\n" if os.name == "nt" else "#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_find_executable_ignores_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    untrusted_repo = tmp_path / "repo"
    trusted_bin = tmp_path / "bin"
    make_fake_command(untrusted_repo, "fakeclaude")
    real = make_fake_command(trusted_bin, "fakeclaude")
    monkeypatch.chdir(untrusted_repo)
    monkeypatch.setenv("PATH", os.pathsep.join([".", str(untrusted_repo), str(trusted_bin)]))

    found = find_executable("fakeclaude")

    assert found is not None
    assert os.path.normcase(found) == os.path.normcase(str(real))  # Windows ignores case


def test_find_executable_returns_none_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    assert find_executable("surely-not-installed") is None


def test_batch_file_detection() -> None:
    assert is_batch_file(r"C:\npm\claude.CMD")
    assert is_batch_file("run.bat")
    assert not is_batch_file(r"C:\bin\claude.exe")
    assert not is_batch_file("/usr/local/bin/claude")


@pytest.mark.parametrize("argument", ["a&b", "a|b", "100%", "a^b", "line\nbreak", "(x)"])
def test_check_batch_arguments_rejects_cmd_special_characters(argument: str) -> None:
    with pytest.raises(ValueError):
        check_batch_arguments(["-p", argument])


def test_check_batch_arguments_accepts_json_and_empty_strings() -> None:
    check_batch_arguments(["--json-schema", '{"type":"object"}', "--tools", ""])


def test_run_with_timeout_passes_stdin_and_reads_utf8() -> None:
    script = "import sys; data = sys.stdin.buffer.read().decode('utf-8'); "
    script += "sys.stdout.buffer.write(('echo:' + data).encode('utf-8'))"

    result = run_with_timeout(
        [sys.executable, "-c", script], input="認証", timeout=30, env=os.environ
    )

    assert result.returncode == 0
    assert result.stdout == "echo:認証"


def test_run_with_timeout_stops_a_slow_command() -> None:
    started = time.monotonic()

    with pytest.raises(subprocess.TimeoutExpired):
        run_with_timeout(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            input="",
            timeout=1,
            env=os.environ,
        )

    assert time.monotonic() - started < 15


def test_run_with_timeout_runs_in_the_given_folder(tmp_path: Path) -> None:
    script = "import os, sys; sys.stdout.write(os.getcwd())"

    result = run_with_timeout(
        [sys.executable, "-c", script], input="", timeout=30, env=os.environ, cwd=tmp_path
    )

    assert os.path.normcase(result.stdout) == os.path.normcase(str(tmp_path))
