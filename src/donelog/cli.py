"""Command-line interface for donelog."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

import typer

from donelog import __version__
from donelog.ask import Answer, AskError
from donelog.ask import ask as answer_question
from donelog.backends import make_backend
from donelog.config import Backend, ConfigError, load_config, write_default_config
from donelog.connect import (
    ConnectResult,
    ConnectStatus,
    format_command,
    mcp_server_args,
    register_command,
    register_with_claude_code,
)
from donelog.console import use_utf8_output
from donelog.export import ExportFormat, render, task_to_dict
from donelog.formatting import format_task_detail, format_task_line
from donelog.models import Source, Status, parse_task_id
from donelog.output import ErrorCode, Output
from donelog.project import (
    CLAUDE_MD_FILENAME,
    CLAUDE_MD_INSTRUCTIONS,
    NotInitializedError,
    add_to_gitignore,
    append_claude_md_instructions,
    create_donelog_dir,
    db_path_for,
    find_project_root,
    has_claude_md_instructions,
    locate_db,
)
from donelog.store import TaskNotFoundError, TaskStore, TaskStoreError, TaskValidationError

APP_HELP = "Record what your AI coding agent did as tasks, and search them later."
DEFAULT_LIMIT = 50

app = typer.Typer(
    name="donelog",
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
JsonOption = Annotated[
    bool,
    typer.Option("--json", help="Print the result as one line of JSON (for scripts and editors)."),
]

ClaudeMdState = Literal["added", "already", "skipped"]


def _store_error_code(error: TaskStoreError) -> ErrorCode:
    if isinstance(error, TaskNotFoundError):
        return ErrorCode.NOT_FOUND
    if isinstance(error, TaskValidationError):
        return ErrorCode.INVALID
    return ErrorCode.DATABASE


@contextmanager
def _open_store(out: Output) -> Iterator[TaskStore]:
    """Open the task database of the current project, turning errors into messages."""
    try:
        store = TaskStore.open(locate_db(Path.cwd()))
    except NotInitializedError as error:
        out.fail(str(error), ErrorCode.NOT_INITIALIZED)
    except TaskStoreError as error:
        out.fail(str(error), _store_error_code(error))
    except sqlite3.Error as error:
        out.fail(f"Could not open the task database: {error}", ErrorCode.DATABASE)
    try:
        with store:
            yield store
    except TaskStoreError as error:
        out.fail(str(error), _store_error_code(error))
    except sqlite3.Error as error:
        out.fail(f"The task database reported an error: {error}", ErrorCode.DATABASE)


def _parse_id(out: Output, text: str) -> int:
    try:
        return parse_task_id(text)
    except ValueError as error:
        out.fail(str(error), ErrorCode.INVALID)


def _show_tasks(
    out: Output, store: TaskStore, query: str, status: Status | None, limit: int
) -> None:
    tasks = store.search(query, status=status, limit=limit + 1 if limit else None)
    shown = tasks[:limit] if limit else tasks
    truncated = len(tasks) > len(shown)
    out.result(
        {
            "count": len(shown),
            "truncated": truncated,
            "tasks": [task_to_dict(task) for task in shown],
        }
    )
    if not shown:
        out.say("No tasks found.")
        return
    for task in shown:
        out.say(format_task_line(task))
    if truncated:
        out.say(f"(Showing the newest {limit}. Use --limit 0 to show all.)")


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"donelog {__version__}")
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


def _set_up_claude_md(out: Output, root: Path, assume_yes: bool) -> ClaudeMdState:
    if has_claude_md_instructions(root):
        out.say("CLAUDE.md already has the donelog instructions.")
        return "already"
    if out.as_json and not assume_yes:
        return "skipped"  # JSON mode never asks. Pass --yes to add the instructions.
    action = "add" if (root / CLAUDE_MD_FILENAME).exists() else "create CLAUDE.md with"
    out.say(f"\ndonelog will {action} these instructions (existing text is kept):\n")
    out.say(CLAUDE_MD_INSTRUCTIONS + "\n")
    if not assume_yes and not typer.confirm("Add them to CLAUDE.md?", default=True):
        out.say("Skipped CLAUDE.md. Run `donelog init` again any time to add them.")
        return "skipped"
    append_claude_md_instructions(root)
    out.say("Updated CLAUDE.md")
    return "added"


def _say_connection(out: Output, connection: ConnectResult | None, manual_command: str) -> None:
    connected = (ConnectStatus.REGISTERED, ConnectStatus.ALREADY_REGISTERED)
    if connection is not None:
        out.say(f"\n{connection.message}")
        if connection.status in connected:
            out.say("Restart Claude Code. `claude mcp list` should show donelog as connected.")
            return
    out.say(
        "\nNext, connect donelog to Claude Code. Run this once in this folder:\n\n"
        f"  {manual_command}\n\n"
        "Then restart Claude Code. `claude mcp list` should show donelog as connected."
    )


@app.command()
def init(
    assume_yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Update CLAUDE.md without asking.")
    ] = False,
    connect_claude: Annotated[
        bool,
        typer.Option("--connect-claude", help="Also register donelog with Claude Code."),
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Set up donelog in the current folder and connect Claude Code."""
    out = Output(as_json)
    root = Path.cwd()
    try:
        created_dir = create_donelog_dir(root)
        out.say("Created .donelog/" if created_dir else ".donelog/ already exists.")
        TaskStore.open(db_path_for(root)).close()
        created_config = write_default_config(root)
        if created_config:
            out.say("Created .donelog/config.json (AI search settings)")
        updated_gitignore = add_to_gitignore(root)
        if updated_gitignore:
            out.say("Added .donelog/ to .gitignore")
        claude_md = _set_up_claude_md(out, root, assume_yes)
    except (TaskStoreError, sqlite3.Error) as error:
        out.fail(f"Could not create the task database: {error}", ErrorCode.DATABASE)
    except OSError as error:
        out.fail(f"Could not set up donelog in {root}: {error}", ErrorCode.IO)

    server_args = mcp_server_args()
    manual_command = format_command(["claude", *register_command(server_args)])
    connection = register_with_claude_code(root, server_args) if connect_claude else None
    out.result(
        {
            "root": str(root),
            "created_dir": created_dir,
            "created_config": created_config,
            "gitignore_updated": updated_gitignore,
            "claude_md": claude_md,
            "register_command": manual_command,
            "claude": connection.to_dict() if connection else None,
        }
    )
    _say_connection(out, connection, manual_command)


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
    as_json: JsonOption = False,
) -> None:
    """Add a task by hand."""
    out = Output(as_json)
    with _open_store(out) as store:
        task = store.add(
            title=title,
            summary=summary,
            status=status,
            source=Source.HUMAN,
            files=files or [],
            tags=tags or [],
        )
    out.result(task_to_dict(task))
    out.say(f"Added {task.display_id}: {task.title}")


@app.command("list")
def list_command(
    status: StatusOption = StatusFilter.ALL,
    limit: LimitOption = DEFAULT_LIMIT,
    as_json: JsonOption = False,
) -> None:
    """List tasks, newest first."""
    out = Output(as_json)
    with _open_store(out) as store:
        _show_tasks(out, store, "", status.to_status(), limit)


@app.command()
def search(
    keywords: Annotated[list[str], typer.Argument(help="Keywords. All of them must match.")],
    status: StatusOption = StatusFilter.ALL,
    limit: LimitOption = DEFAULT_LIMIT,
    as_json: JsonOption = False,
) -> None:
    """Search tasks by keywords in the title, summary, files and tags."""
    out = Output(as_json)
    with _open_store(out) as store:
        _show_tasks(out, store, " ".join(keywords), status.to_status(), limit)


@app.command()
def show(task_id: TaskIdArgument, as_json: JsonOption = False) -> None:
    """Show the details of one task."""
    out = Output(as_json)
    parsed = _parse_id(out, task_id)
    with _open_store(out) as store:
        task = store.get(parsed)
    out.result(task_to_dict(task))
    out.say(format_task_detail(task))


@app.command()
def done(task_id: TaskIdArgument, as_json: JsonOption = False) -> None:
    """Mark a task as done."""
    out = Output(as_json)
    parsed = _parse_id(out, task_id)
    with _open_store(out) as store:
        task = store.get(parsed)
        already_done = task.status is Status.DONE
        if not already_done:
            task = store.update(parsed, status=Status.DONE)
    out.result({"task": task_to_dict(task), "already_done": already_done})
    if already_done:
        out.say(f"{task.display_id} is already done.")
    else:
        out.say(f"Marked {task.display_id} as done: {task.title}")


@app.command("status")
def status_command(
    task_id: TaskIdArgument,
    new_status: Annotated[Status, typer.Argument(metavar="STATUS", help="New status.")],
    as_json: JsonOption = False,
) -> None:
    """Change the status of a task (todo, in_progress or done)."""
    out = Output(as_json)
    parsed = _parse_id(out, task_id)
    with _open_store(out) as store:
        task = store.get(parsed)
        changed = task.status is not new_status
        if changed:
            task = store.update(parsed, status=new_status)
    out.result({"task": task_to_dict(task), "changed": changed})
    if changed:
        out.say(f"Changed {task.display_id} to {task.status.value}: {task.title}")
    else:
        out.say(f"{task.display_id} is already {task.status.value}.")


@app.command()
def export(
    export_format: Annotated[
        ExportFormat, typer.Option("--format", "-f", help="Output format.")
    ] = ExportFormat.MD,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write to this file instead of the screen."),
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Export all tasks as Markdown or JSON."""
    out = Output(as_json)
    if as_json and output is None:
        out.fail(
            "--json needs --output, because the export itself goes to the screen.",
            ErrorCode.INVALID,
        )
    with _open_store(out) as store:
        tasks = store.all_tasks()
    text = render(tasks, export_format)
    if output is None:
        typer.echo(text, nl=False)
        return
    try:
        output.write_text(text, encoding="utf-8", newline="\n")
    except OSError as error:
        out.fail(f"Could not write {output}: {error}", ErrorCode.IO)
    out.result({"path": str(output.resolve()), "count": len(tasks), "format": export_format.value})
    out.say(f"Exported to {output}")


_BACKEND_NAMES = {Backend.CLAUDE_CODE: "Claude Code", Backend.ANTHROPIC_API: "the Anthropic API"}


def _answer_to_dict(answer: Answer) -> dict[str, object]:
    return {
        "verdict": answer.verdict.value,
        "label": answer.verdict.label,
        "explanation": answer.explanation,
        "tasks": [task_to_dict(task) for task in answer.tasks],
        "dropped_ids": list(answer.dropped_ids),
    }


def _print_answer(out: Output, answer: Answer) -> None:
    out.say(f"Answer: {answer.verdict.label}")
    if answer.explanation:
        out.say(answer.explanation)
    out.say("")
    if answer.tasks:
        out.say("Evidence:")
        for task in answer.tasks:
            out.say(f"  {format_task_line(task)}")
    else:
        out.say("Evidence: none")
    if answer.dropped_ids:
        count = len(answer.dropped_ids)
        noun = "ID" if count == 1 else "IDs"
        out.say(f"(Removed {count} task {noun} that the task log does not have.)", err=True)


@app.command()
def ask(
    question: Annotated[
        list[str], typer.Argument(help='Your question, e.g. "Is the login feature done?"')
    ],
    backend: Annotated[
        Backend | None,
        typer.Option("--backend", "-b", help="AI to use (default: .donelog/config.json)."),
    ] = None,
    as_json: JsonOption = False,
) -> None:
    """Ask in plain words. The AI answers only from the recorded tasks."""
    out = Output(as_json)
    root = find_project_root(Path.cwd())
    if root is None:
        out.fail(str(NotInitializedError(Path.cwd().resolve())), ErrorCode.NOT_INITIALIZED)
    try:
        config = load_config(root)
    except ConfigError as error:
        out.fail(str(error), ErrorCode.CONFIG)
    with _open_store(out) as store:
        tasks = store.list_tasks()

    chosen = backend or config.ask_backend
    if tasks:
        out.say(f"Asking {_BACKEND_NAMES[chosen]}...", err=True)
    try:
        answer = answer_question(" ".join(question), tasks, make_backend(config, chosen))
    except AskError as error:
        out.fail(str(error), ErrorCode.ASK_FAILED)
    out.result(_answer_to_dict(answer))
    _print_answer(out, answer)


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
    from donelog.mcp_server import run_server  # imported here to keep other commands fast

    run_server(project_dir or Path.cwd())


def run() -> None:
    """Entry point for the `donelog` command."""
    use_utf8_output()
    app(prog_name="donelog")
