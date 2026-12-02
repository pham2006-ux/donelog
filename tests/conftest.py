from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from donelog.cli import app

InvokeCli = Callable[..., Result]


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty project folder that is also the current directory."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def cli() -> InvokeCli:
    runner = CliRunner()

    def invoke(*args: str, input: str | None = None) -> Result:
        return runner.invoke(app, list(args), input=input)

    return invoke


@pytest.fixture
def initialized(project: Path, cli: InvokeCli) -> Path:
    """A project where `donelog init` has already been run."""
    result = cli("init", "--yes")
    assert result.exit_code == 0, result.output
    return project
