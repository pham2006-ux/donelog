"""Command-line interface for tasklog."""

import shutil
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from tasklog import __version__
from tasklog.ask import Answer, AskError
from tasklog.ask import ask as answer_question
from tasklog.backends import make_backend
from tasklog.config import Backend, ConfigError, load_config, write_default_config
from tasklog.console import use_utf8_output
from tasklog.export import ExportFormat, render
from tasklog.formatting import format_task_detail, format_task_line
from tasklog.models import Source, Status, parse_task_id
from tasklog.project import (
    CLAUDE_MD_FILENAME,
    CLAUDE_MD_INSTRUCTIONS,
    NotInitializedError,
    add_to_gitignore,
    append_claude_md_instructions,
    create_tasklog_dir,
    db_path_for,
    find_project_root,
    has_claude_md_instructions,
    locate_db,
)
from tasklog.store import TaskStore, TaskStoreError

APP_HELP = "Record what your AI coding agent did as tasks, and search them later."
DEFAULT_LIMIT = 50

app = typer.Typer(
    name="tasklog",
    help=APP_HELP,
    no_args_is_help=True,
    add_completion=False,
)


class StatusFilter(StrEnum):
    ALL = "all"
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"

    def to_status(self) -> Status | None:
        return None if self is StatusFilter.ALL else Status(self.value)


StatusOption = Annotated[
    StatusFilter,
    typer.Option("--status", "-s", help="Show only tasks with this status."),
]
LimitOption = Annotated[
    int,
    typer.Option("--limit", "-n", min=0, help="Maximum number of tasks to show (0 = all)."),
]
TaskIdArgument = Annotated[str, typer.Argument(help="Task ID, e.g. T-0001 or 1.")]


def _fail(message: str) -> NoReturn:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(code=1)


@contextmanager
def _open_store() -> Iterator[TaskStore]:
    """Open the task database of the current project, turning errors into messages."""
    try:
        store = TaskStore.open(locate_db(Path.cwd()))
    except (NotInitializedError, TaskStoreError) as error:
        _fail(str(error))
    except sqlite3.Error as error:
        _fail(f"Could not open the task database: {error}")
    try:
        with store:
            yield store
    except TaskStoreError as error:
        _fail(str(error))
    except sqlite3.Error as error:
        _fail(f"The task database reported an error: {error}")


def _parse_id(text: str) -> int:
    try:
        return parse_task_id(text)
    except ValueError as error:
        _fail(str(error))


def _print_task_lines(store: TaskStore, query: str, status: Status | None, limit: int) -> None:
    tasks = store.search(query, status=status, limit=limit + 1 if limit else None)
    if not tasks:
        typer.echo("No tasks found.")
        return
    shown = tasks[:limit] if limit else tasks
    for task in shown:
        typer.echo(format_task_line(task))
    if len(tasks) > len(shown):
        typer.echo(f"(Showing the newest {limit}. Use --limit 0 to show all.)")


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"tasklog {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_print_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Record what your AI coding agent did as tasks, and search them later."""


def _mcp_server_command() -> str:
    """The command Claude Code should run to start the tasklog MCP server.

    A globally installed `tasklog` (e.g. `uv tool install`) can be called by name.
    A development copy run with `uv run` is only on PATH inside its own virtual
    environment, so Claude Code needs the full path to that Python instead.
    """
    found = shutil.which("tasklog")
    if found and not Path(found).resolve().is_relative_to(Path(sys.prefix).resolve()):
        return "tasklog mcp"
    return f'"{sys.executable}" -m tasklog mcp'


def _set_up_claude_md(root: Path, assume_yes: bool) -> None:
    if has_claude_md_instructions(root):
        typer.echo("CLAUDE.md already has the tasklog instructions.")
        return
    action = "add" if (root / CLAUDE_MD_FILENAME).exists() else "create CLAUDE.md with"
    typer.echo(f"\ntasklog will {action} these instructions (existing text is kept):\n")
    typer.echo(CLAUDE_MD_INSTRUCTIONS + "\n")
    if not assume_yes and not typer.confirm("Add them to CLAUDE.md?", default=True):
        typer.echo("Skipped CLAUDE.md. Run `tasklog init` again any time to add them.")
        return
    append_claude_md_instructions(root)
    typer.echo("Updated CLAUDE.md")


@app.command()
def init(
    assume_yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Update CLAUDE.md without asking.")
    ] = False,
) -> None:
    """Set up tasklog in the current folder and show how to connect Claude Code."""
    root = Path.cwd()
    if create_tasklog_dir(root):
        typer.echo("Created .tasklog/")
    else:
        typer.echo(".tasklog/ already exists.")
    try:
        TaskStore.open(db_path_for(root)).close()
    except (TaskStoreError, sqlite3.Error) as error:
        _fail(f"Could not create the task database: {error}")

    if write_default_config(root):
        typer.echo("Created .tasklog/config.json (AI search settings)")
    if add_to_gitignore(root):
        typer.echo("Added .tasklog/ to .gitignore")

    _set_up_claude_md(root, assume_yes)

    typer.echo(
        "\nNext, connect tasklog to Claude Code. Run this once in this folder:\n\n"
        f"  claude mcp add tasklog -- {_mcp_server_command()}\n\n"
        "Then restart Claude Code. `claude mcp list` should show tasklog as connected."
    )


@app.command()
def add(
    title: Annotated[str, typer.Argument(help="Short title (60 characters or fewer).")],
    summary: Annotated[
        str, typer.Option("--summary", "-m", help="What was done (bullet points).")
    ] = "",
    status: Annotated[Status, typer.Option("--status", help="Initial status.")] = Status.TODO,
    files: Annotated[
        list[str] | None, typer.Option("--file", "-f", help="Changed file (repeatable).")
    ] = None,
    tags: Annotated[list[str] | None, typer.Option("--tag", "-t", help="Tag (repeatable).")] = None,
) -> None:
    """Add a task by hand."""
    with _open_store() as store:
        task = store.add(
            title=title,
            summary=summary,
            status=status,
            source=Source.HUMAN,
            files=files or [],
            tags=tags or [],
        )
    typer.echo(f"Added {task.display_id}: {task.title}")


@app.command("list")
def list_command(
    status: StatusOption = StatusFilter.ALL,
    limit: LimitOption = DEFAULT_LIMIT,
) -> None:
    """List tasks, newest first."""
    with _open_store() as store:
        _print_task_lines(store, "", status.to_status(), limit)


@app.command()
def search(
    keywords: Annotated[list[str], typer.Argument(help="Keywords. All of them must match.")],
    status: StatusOption = StatusFilter.ALL,
    limit: LimitOption = DEFAULT_LIMIT,
) -> None:
    """Search tasks by keywords in the title, summary, files and tags."""
    with _open_store() as store:
        _print_task_lines(store, " ".join(keywords), status.to_status(), limit)


@app.command()
def show(task_id: TaskIdArgument) -> None:
    """Show the details of one task."""
    parsed = _parse_id(task_id)
    with _open_store() as store:
        task = store.get(parsed)
    typer.echo(format_task_detail(task))


@app.command()
def done(task_id: TaskIdArgument) -> None:
    """Mark a task as done."""
    parsed = _parse_id(task_id)
    with _open_store() as store:
        task = store.get(parsed)
        if task.status is Status.DONE:
            typer.echo(f"{task.display_id} is already done.")
            return
        task = store.update(parsed, status=Status.DONE)
    typer.echo(f"Marked {task.display_id} as done: {task.title}")


@app.command()
def export(
    export_format: Annotated[
        ExportFormat, typer.Option("--format", "-f", help="Output format.")
    ] = ExportFormat.MD,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write to this file instead of the screen."),
    ] = None,
) -> None:
    """Export all tasks as Markdown or JSON."""
    with _open_store() as store:
        text = render(store.all_tasks(), export_format)
    if output is None:
        typer.echo(text, nl=False)
        return
    try:
        output.write_text(text, encoding="utf-8", newline="\n")
    except OSError as error:
        _fail(f"Could not write {output}: {error}")
    typer.echo(f"Exported to {output}")


_BACKEND_NAMES = {Backend.CLAUDE_CODE: "Claude Code", Backend.ANTHROPIC_API: "the Anthropic API"}


def _print_answer(answer: Answer) -> None:
    typer.echo(f"Answer: {answer.verdict.label}")
    if answer.explanation:
        typer.echo(answer.explanation)
    typer.echo("")
    if answer.tasks:
        typer.echo("Evidence:")
        for task in answer.tasks:
            typer.echo(f"  {format_task_line(task)}")
    else:
        typer.echo("Evidence: none")
    if answer.dropped_ids:
        count = len(answer.dropped_ids)
        noun = "ID" if count == 1 else "IDs"
        typer.echo(f"(Removed {count} task {noun} that the task log does not have.)", err=True)


@app.command()
def ask(
    question: Annotated[
        list[str], typer.Argument(help='Your question, e.g. "Is the login feature done?"')
    ],
    backend: Annotated[
        Backend | None,
        typer.Option("--backend", "-b", help="AI to use (default: .tasklog/config.json)."),
    ] = None,
) -> None:
    """Ask in plain words. The AI answers only from the recorded tasks."""
    root = find_project_root(Path.cwd())
    if root is None:
        _fail(str(NotInitializedError(Path.cwd().resolve())))
    try:
        config = load_config(root)
    except ConfigError as error:
        _fail(str(error))
    with _open_store() as store:
        tasks = store.list_tasks()

    chosen = backend or config.ask_backend
    if tasks:
        typer.echo(f"Asking {_BACKEND_NAMES[chosen]}...", err=True)
    try:
        answer = answer_question(" ".join(question), tasks, make_backend(config, chosen))
    except AskError as error:
        _fail(str(error))
    _print_answer(answer)


@app.command()
def mcp(
    project_dir: Annotated[
        Path | None,
        typer.Option(
            "--project-dir",
            help="Project folder to use (default: the current folder or its parents).",
        ),
    ] = None,
) -> None:
    """Start the MCP server (Claude Code runs this for you)."""
    from tasklog.mcp_server import run_server  # imported here to keep other commands fast

    run_server(project_dir or Path.cwd())


def run() -> None:
    """Entry point for the `tasklog` command."""
    use_utf8_output()
    app(prog_name="tasklog")
