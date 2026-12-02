"""MCP server that lets AI agents such as Claude Code record and search tasks.

Claude Code starts this with `donelog mcp` and talks to it over stdin/stdout.
The database is opened for each tool call, so the CLI can be used at the same time.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, NotRequired

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from typing_extensions import TypedDict  # pydantic needs this one on Python 3.11

from donelog import __version__
from donelog.export import task_to_dict
from donelog.models import Source, Status, format_task_id, parse_task_id
from donelog.project import NotInitializedError, locate_db
from donelog.store import TaskStore, TaskStoreError

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

StatusName = Literal["todo", "in_progress", "done"]
StatusFilterName = Literal["all", "todo", "in_progress", "done"]

DEFAULT_CHECK_LIMIT = 5
MAX_TODO_TASKS = 100

CheckResult = Literal["confirmed", "not_done"]

SERVER_INSTRUCTIONS = """\
donelog keeps a record of the work in this project. A task is "todo",
"in_progress" or "done". Use these tools every time you change files, even for a
small change, in this order:
1. Check first. Before your first change in a session, call list_unverified_tasks.
   For each done task it returns, check the code (and run the tests, if any) to
   see whether the work is really finished, then call verify_task. If it is not
   finished, use "not_done" (the task goes back to in_progress with your note),
   tell the user what is wrong, and ask for their permission before you fix it.
2. Start. Call add_task with status "in_progress". If the work is already a todo
   task, call update_task to set it to "in_progress" instead.
3. Finish. Call update_task with status "done" and a summary of what you did as
   3 to 5 bullet points.
Also:
- Record each piece of work as its own task.
- When the user gives you a requirements document or a list of things to do and
  wants tasks, split it into tasks (one per feature or piece of work). Show the
  list to the user first, and register it with add_todo_tasks only after they agree.
- When asked whether something is done, use search_tasks or list_tasks and answer
  only from the recorded tasks."""


class TodoTaskInput(TypedDict):
    title: str
    summary: str
    tags: NotRequired[list[str]]


def _client_name(ctx: Context) -> str | None:
    params = ctx.session.client_params
    if params is None or params.client_info is None:
        return None
    return params.client_info.name or None


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, MAX_LIMIT))


def _status_filter(status: StatusFilterName) -> Status | None:
    return None if status == "all" else Status(status)


def _normalize_summary(summary: str) -> str:
    """Turn a literal backslash-n into a real line break.

    Agents sometimes send "- a\\n- b" (escaped) instead of two lines. A summary
    that has no real line break but has escaped ones is clearly meant as lines.
    """
    if "\n" not in summary and "\\n" in summary:
        return summary.replace("\\r\\n", "\n").replace("\\n", "\n")
    return summary


def _parse_id(task_id: str | int) -> int:
    try:
        return parse_task_id(str(task_id))
    except ValueError as error:
        raise ToolError(str(error)) from error


def create_server(start_dir: Path) -> MCPServer:
    """Build the MCP server for the project that contains `start_dir`."""
    server = MCPServer(name="donelog", instructions=SERVER_INSTRUCTIONS, version=__version__)

    @contextmanager
    def open_store() -> Iterator[TaskStore]:
        try:
            db_path = locate_db(start_dir)
        except NotInitializedError as error:
            raise ToolError(
                f"donelog is not set up for {error.start}. "
                "Ask the user to run `donelog init` in the project folder."
            ) from error
        try:
            with TaskStore.open(db_path) as store:
                yield store
        except TaskStoreError as error:
            raise ToolError(str(error)) from error

    @server.tool()
    def add_task(
        title: str,
        summary: str,
        ctx: Context,
        status: StatusName = "todo",
        files: list[str] | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, object]:
        """Record one piece of work as a task and return it.

        Use status "in_progress" when you start the work, or "done" if it is
        already finished. `title` must be 60 characters or fewer. `summary`
        describes what you did as 3 to 5 bullet points ("- ..."). `files` are the
        paths you created or changed; `tags` are short keywords such as "auth".
        If a todo or in-progress task already has this exact title and `status`
        moves it forward, that task is started instead of adding a second one: it
        keeps its summary and gets yours below it, and `reused` is true.
        """
        with open_store() as store:
            task, reused = store.add_or_resume(
                title=title,
                summary=_normalize_summary(summary),
                status=Status(status),
                source=Source.AI,
                agent=_client_name(ctx),
                files=files or [],
                tags=tags or [],
            )
        return {**task_to_dict(task), "reused": reused}

    @server.tool()
    def update_task(
        id: str | int,
        status: StatusName | None = None,
        summary: str | None = None,
    ) -> dict[str, object]:
        """Change the status and/or summary of a task and return it.

        `id` is the task ID such as "T-0001". When the work is finished, set
        status to "done" and replace the summary with 3 to 5 bullet points.
        """
        if status is None and summary is None:
            raise ToolError("Nothing to update. Give a new status, a new summary, or both.")
        task_id = _parse_id(id)
        with open_store() as store:
            task = store.update(
                task_id,
                status=Status(status) if status is not None else None,
                summary=_normalize_summary(summary) if summary is not None else None,
            )
        return task_to_dict(task)

    @server.tool()
    def search_tasks(
        query: str,
        status: StatusFilterName = "all",
        limit: int = DEFAULT_LIMIT,
    ) -> dict[str, object]:
        """Find tasks by keywords, newest first.

        Every space-separated keyword must appear in the title, summary, a file
        path or a tag. Short Japanese words such as "認証" work too.
        """
        with open_store() as store:
            tasks = store.search(query, status=_status_filter(status), limit=_clamp_limit(limit))
        return {"count": len(tasks), "tasks": [task_to_dict(task) for task in tasks]}

    @server.tool()
    def list_tasks(
        status: StatusFilterName = "all",
        limit: int = DEFAULT_LIMIT,
    ) -> dict[str, object]:
        """List tasks, newest first."""
        with open_store() as store:
            tasks = store.list_tasks(status=_status_filter(status), limit=_clamp_limit(limit))
        return {"count": len(tasks), "tasks": [task_to_dict(task) for task in tasks]}

    @server.tool()
    def get_task(id: str | int) -> dict[str, object]:
        """Return the full details of one task. `id` is a task ID such as "T-0001"."""
        task_id = _parse_id(id)
        with open_store() as store:
            task = store.get(task_id)
        return task_to_dict(task)

    @server.tool()
    def add_todo_tasks(tasks: list[TodoTaskInput], ctx: Context) -> dict[str, object]:
        """Register planned work as "todo" tasks, all at once.

        Use this after the user has agreed to the list, for example the tasks you
        made from a requirements document. Each item has a `title` (60 characters or
        fewer), a `summary` that says what has to be done and how to tell it is
        finished (bullet points "- ..."), and optional `tags`. A title that is
        already in the task log (whatever its status) is skipped, so the same document
        can be used again.
        Returns the added tasks and the skipped titles with the existing task ID.
        """
        if not tasks:
            raise ToolError("Give at least one task.")
        if len(tasks) > MAX_TODO_TASKS:
            raise ToolError(f"Give at most {MAX_TODO_TASKS} tasks at once (got {len(tasks)}).")
        agent = _client_name(ctx)
        items = [
            {
                "title": item["title"],
                "summary": _normalize_summary(item["summary"]),
                "status": Status.TODO,
                "source": Source.AI,
                "agent": agent,
                "tags": item.get("tags", []),
            }
            for item in tasks
        ]
        with open_store() as store:
            added, skipped = store.add_new(items)
        return {
            "added": [task_to_dict(task) for task in added],
            "skipped": [
                {"title": title, "existing_id": format_task_id(task_id)}
                for title, task_id in skipped
            ],
        }

    @server.tool()
    def list_unverified_tasks(limit: int = DEFAULT_CHECK_LIMIT) -> dict[str, object]:
        """List done tasks that no AI has checked yet, most recently completed first.

        Check each one (read the code, run the tests) and report with verify_task.
        `total` is how many done tasks are waiting to be checked in all.
        """
        with open_store() as store:
            tasks = store.list_unverified(limit=_clamp_limit(limit))
            total = store.count_unverified()
        return {
            "count": len(tasks),
            "total": total,
            "tasks": [task_to_dict(task) for task in tasks],
        }

    @server.tool()
    def verify_task(id: str | int, result: CheckResult, note: str) -> dict[str, object]:
        """Record whether a done task is really finished, and return it.

        "confirmed": the work is finished; the task stays done and is marked verified.
        "not_done": something is missing or broken; the task goes back to
        "in_progress". Either way, `note` says in one or two sentences what you
        checked or what is wrong, in the language the user writes in. After
        "not_done", tell the user what is wrong and ask for their permission before
        you fix it.
        """
        task_id = _parse_id(id)
        with open_store() as store:
            task = store.record_check(task_id, confirmed=result == "confirmed", note=note)
        return task_to_dict(task)

    return server


def run_server(start_dir: Path) -> None:
    """Start the MCP server over stdin/stdout (blocks until the client disconnects)."""
    create_server(start_dir).run("stdio")
