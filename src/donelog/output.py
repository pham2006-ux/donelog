"""Print command results as text for people, or as JSON for programs (`--json`).

In JSON mode every command prints exactly one line to stdout:

    {"ok": true, "data": {...}}
    {"ok": false, "error": {"code": "not_found", "message": "..."}}

The VS Code extension reads this, so the shape must stay stable.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import NoReturn

import typer


class ErrorCode(StrEnum):
    NOT_INITIALIZED = "not_initialized"
    NOT_FOUND = "not_found"
    INVALID = "invalid"
    CONFIG = "config"
    ASK_FAILED = "ask_failed"
    DATABASE = "database"
    IO = "io"
    # `restore`: a task changed after the step that Undo or Redo would put back.
    CONFLICT = "conflict"


@dataclass(frozen=True)
class Output:
    as_json: bool = False

    def say(self, message: str = "", *, err: bool = False) -> None:
        """Print a message for people. Nothing is printed in JSON mode."""
        if not self.as_json:
            typer.echo(message, err=err)

    def result(self, data: Mapping[str, object]) -> None:
        """Print the final result. Only used in JSON mode."""
        if self.as_json:
            typer.echo(json.dumps({"ok": True, "data": data}, ensure_ascii=False))

    def fail(self, message: str, code: ErrorCode) -> NoReturn:
        if self.as_json:
            error = {"code": code.value, "message": message}
            typer.echo(json.dumps({"ok": False, "error": error}, ensure_ascii=False))
        else:
            typer.echo(f"Error: {message}", err=True)
        raise typer.Exit(code=1)
