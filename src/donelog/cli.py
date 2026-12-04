"""Command-line interface for donelog."""

import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

import typer

from donelog import __version__
from donelog.api_backends import PROVIDERS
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
from donelog.doctor import CHECK_TITLES, Check, CheckState, run_checks
from donelog.export import ExportFormat, render, task_to_dict
from donelog.formatting import (
    format_counts,
    format_task_detail,
    format_task_line,
    printable,
    use_color,
)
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
from donelog.store import (
    Change,
    TaskConflictError,
    TaskNotFoundError,
    TaskStore,
    TaskStoreError,
    TaskValidationError,
)
from donelog.undo import MAX_INPUT_BYTES, RestoreInputError, parse_restore_input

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
    if isinstance(error, TaskConflictError):
        return ErrorCode.CONFLICT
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


NO_TASKS_YET = (
    "No tasks yet. Claude Code adds them as it works here, "
    'or add one yourself: donelog add "Write the README"'
)


def _show_tasks(
    out: Output,
    store: TaskStore,
    query: str,
    status: Status | None,
    limit: int,
    *,
    empty_message: str = "No tasks found.",
    show_counts: bool = False,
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
        out.say(empty_message)
        return
    for task in shown:
        out.say(format_task_line(task))
    if truncated:
        out.say(f"(Showing the newest {limit}. Use --limit 0 to show all.)")
    if show_counts and not out.as_json:
        out.say(f"\n{format_counts({item: store.count(item) for item in Status})}")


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
    out.say(f"Added {task.display_id}: {printable(task.title)}")


@app.command("list")
def list_command(
    status: StatusOption = StatusFilter.ALL,
    limit: LimitOption = DEFAULT_LIMIT,
    as_json: JsonOption = False,
) -> None:
    """List tasks, newest first."""
    out = Output(as_json)
    chosen = status.to_status()
    with _open_store(out) as store:
        if chosen is None and store.count() == 0:
            empty = NO_TASKS_YET
        else:
            empty = f"No {chosen.value} tasks." if chosen else "No tasks found."
        _show_tasks(out, store, "", chosen, limit, empty_message=empty, show_counts=chosen is None)


@app.command()
def search(
    keywords: Annotated[list[str], typer.Argument(help="Keywords. All of them must match.")],
    status: StatusOption = StatusFilter.ALL,
    limit: LimitOption = DEFAULT_LIMIT,
    as_json: JsonOption = False,
) -> None:
    """Search tasks by keywords in the title, summary, files and tags."""
    out = Output(as_json)
    query = " ".join(keywords)
    with _open_store(out) as store:
        _show_tasks(
            out, store, query, status.to_status(), limit, empty_message=f'No tasks match "{query}".'
        )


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
        out.say(f"Marked {task.display_id} as done: {printable(task.title)}")


TaskIdsArgument = Annotated[
    list[str], typer.Argument(metavar="ID", help="Task IDs, e.g. T-0001 2 3.")
]


@app.command("status")
def status_command(
    task_ids: Annotated[list[str], typer.Argument(metavar="ID", help="One or more task IDs.")],
    new_status: Annotated[Status, typer.Argument(metavar="STATUS", help="New status.")],
    as_json: JsonOption = False,
) -> None:
    """Change the status of one or more tasks (todo, in_progress or done).

    With several IDs, either all of them change or, if one is missing, none.
    """
    out = Output(as_json)
    parsed = [_parse_id(out, task_id) for task_id in task_ids]
    with _open_store(out) as store:
        results = store.set_status_many(parsed, new_status)
    first = results[0]
    out.result(
        {
            # "task" and "changed" repeat the first result, for scripts written for one ID.
            "task": task_to_dict(first.task),
            "changed": first.changed,
            # "before" is each task as it was, so that an editor can undo the change.
            "results": [_change_to_dict(result) for result in results],
        }
    )
    for result in results:
        task = result.task
        if result.changed:
            out.say(f"Changed {task.display_id} to {task.status.value}: {printable(task.title)}")
        else:
            out.say(f"{task.display_id} is already {task.status.value}.")


def _change_to_dict(change: Change) -> dict[str, object]:
    return {
        "task": task_to_dict(change.task),
        "changed": change.changed,
        "before": task_to_dict(change.before),
    }


@app.command()
def edit(
    task_id: TaskIdArgument,
    title: Annotated[str | None, typer.Option("--title", help="New title.")] = None,
    summary: Annotated[
        str | None, typer.Option("--summary", "-m", help="New summary (replaces the old one).")
    ] = None,
    status: Annotated[Status | None, typer.Option("--status", help="New status.")] = None,
    files: Annotated[
        list[str] | None,
        typer.Option("--file", "-f", help="File (repeatable). Replaces the old files."),
    ] = None,
    no_files: Annotated[bool, typer.Option("--no-files", help="Remove all files.")] = False,
    tags: Annotated[
        list[str] | None,
        typer.Option("--tag", "-t", help="Tag (repeatable). Replaces the old tags."),
    ] = None,
    no_tags: Annotated[bool, typer.Option("--no-tags", help="Remove all tags.")] = False,
    as_json: JsonOption = False,
) -> None:
    """Edit a task. Only the options you give change; the rest stays as it is."""
    out = Output(as_json)
    parsed = _parse_id(out, task_id)
    if files and no_files:
        out.fail("Use either --file or --no-files, not both.", ErrorCode.INVALID)
    if tags and no_tags:
        out.fail("Use either --tag or --no-tags, not both.", ErrorCode.INVALID)
    with _open_store(out) as store:
        change = store.edit(
            parsed,
            title=title,
            status=status,
            summary=summary,
            files=[] if no_files else files,
            tags=[] if no_tags else tags,
        )
    task = change.task
    out.result(_change_to_dict(change))
    if change.changed:
        out.say(f"Edited {task.display_id}: {printable(task.title)}")
    else:
        out.say(f"{task.display_id} is unchanged.")


@app.command()
def delete(
    task_ids: TaskIdsArgument,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Delete without asking.")] = False,
    as_json: JsonOption = False,
) -> None:
    """Delete tasks for good. Either all of them are deleted or, if one is missing, none."""
    out = Output(as_json)
    parsed = list(dict.fromkeys(_parse_id(out, task_id) for task_id in task_ids))
    if as_json and not yes:
        out.fail("Add --yes to delete with --json (JSON mode never asks).", ErrorCode.INVALID)
    with _open_store(out) as store:
        tasks = [store.get(task_id) for task_id in parsed]
        if not yes:
            for task in tasks:
                out.say(f"  {task.display_id}  {printable(task.title)}")
            count = f"{len(tasks)} task" + ("s" if len(tasks) != 1 else "")
            if not typer.confirm(f"Delete {count}? This cannot be undone.", default=False):
                out.say("Nothing was deleted.")
                raise typer.Exit(code=1)
        deleted = store.delete_many(parsed)
    out.result({"deleted": [task_to_dict(task) for task in deleted]})
    for task in deleted:
        out.say(f"Deleted {task.display_id}: {printable(task.title)}")


# Hidden from --help: editors use it for Undo and Redo, people do not type it.
@app.command(hidden=True)
def restore(as_json: JsonOption = False) -> None:
    """Put tasks back exactly as given (the editor's Undo and Redo).

    Reads {"changes": [{"id": 3, "expected": TASK or null, "task": TASK or null}]}
    from standard input, as UTF-8. "expected" is how the task must look now and
    "task" is what to write (null deletes it). Nothing changes when one task does
    not look like "expected" any more.
    """
    out = Output(as_json)
    data = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        out.fail(
            f"The input is larger than {MAX_INPUT_BYTES // (1024 * 1024)} MB.", ErrorCode.INVALID
        )
    try:
        items = parse_restore_input(data.decode("utf-8"))
    except (RestoreInputError, UnicodeDecodeError) as error:
        out.fail(str(error), ErrorCode.INVALID)
    with _open_store(out) as store:
        store.restore(items)
    out.result({"restored": len(items)})
    out.say(f"Put back {len(items)} task(s).")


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


_BACKEND_NAMES = {
    Backend.CLAUDE_CODE: "Claude Code",
    **{backend: provider.name for backend, provider in PROVIDERS.items()},
}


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
        out.say(printable(answer.explanation, multiline=True))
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
        out.say(f"Asking {_BACKEND_NAMES[chosen]}... (this usually takes 10-30 seconds)", err=True)
    try:
        answer = answer_question(" ".join(question), tasks, make_backend(config, chosen))
    except AskError as error:
        out.fail(str(error), ErrorCode.ASK_FAILED)
    out.result(_answer_to_dict(answer))
    _print_answer(out, answer)


_CHECK_MARKS = {
    CheckState.OK: ("✓", "green"),
    CheckState.WARNING: ("!", "yellow"),
    CheckState.ERROR: ("✗", "red"),
}
_CHECK_TITLE_WIDTH = max(len(title) for title in CHECK_TITLES.values())


def _format_check(check: Check) -> str:
    mark, color = _CHECK_MARKS[check.state]
    if use_color():
        mark = typer.style(mark, fg=color, bold=True)
    title = CHECK_TITLES.get(check.id, check.id).ljust(_CHECK_TITLE_WIDTH)
    lines = [f"{mark} {title}  {check.message}"]
    if check.fix:
        lines.append(f"{' ' * (_CHECK_TITLE_WIDTH + 4)}→ {check.fix}")
    return "\n".join(lines)


def _doctor_summary(errors: int, warnings: int) -> str:
    if errors:
        noun = "problem" if errors == 1 else "problems"
        return f"{errors} {noun} found. Fix the ✗ items first, then run `donelog doctor` again."
    if warnings:
        noun = "warning" if warnings == 1 else "warnings"
        return f"donelog works, with {warnings} {noun} above."
    return "Everything looks good."


@app.command()
def doctor(as_json: JsonOption = False) -> None:
    """Check the setup: the task log, CLAUDE.md and the connection to Claude Code.

    Exits with 1 when a check found a problem (not for warnings). With --json the
    exit code is 0 and the problems are in the result.
    """
    out = Output(as_json)
    # sys.version instead of platform.python_version(): importing platform takes 30 ms.
    out.say(f"donelog {__version__}, Python {sys.version.split()[0]}")
    out.say("Checking... (asking Claude Code takes a few seconds)\n", err=True)
    checks = run_checks(Path.cwd())
    errors = sum(check.state is CheckState.ERROR for check in checks)
    warnings = sum(check.state is CheckState.WARNING for check in checks)
    out.result(
        {
            "version": __version__,
            "errors": errors,
            "warnings": warnings,
            "checks": [check.to_dict() for check in checks],
        }
    )
    for check in checks:
        out.say(_format_check(check))
    out.say(f"\n{_doctor_summary(errors, warnings)}")
    if errors and not as_json:
        raise typer.Exit(code=1)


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
