"""MCP server that lets AI agents such as Claude Code record and search tasks.

Claude Code starts this with `tasklog mcp` and talks to it over stdin/stdout.
The database is opened for each tool call, so the CLI can be used at the same time.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from tasklog import __version__
from tasklog.export import task_to_dict
from tasklog.models import Source, Status, parse_task_id
from tasklog.project import NotInitializedError, locate_db
from tasklog.store import TaskStore, TaskStoreError

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

StatusName = Literal["todo", "in_progress", "done"]
StatusFilterName = Literal["all", "todo", "in_progress", "done"]

SERVER_INSTRUCTIONS = """\
tasklog keeps a record of the work you do in this project.
- When you start a piece of work, call add_task with status "in_progress".
- When you finish it, call update_task with status "done" and a summary of what
  you did as 3 to 5 bullet points.
- Record each piece of work as its own task.
- When asked whether something is done, use search_tasks or list_tasks and answer
  only from the recorded tasks."""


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
    server = MCPServer(name="tasklog", instructions=SERVER_INSTRUCTIONS, version=__version__)

    @contextmanager
    def open_store() -> Iterator[TaskStore]:
        try:
            db_path = locate_db(start_dir)
        except NotInitializedError as error:
            raise ToolError(
                f"tasklog is not set up for {error.start}. "
                "Ask the user to run `tasklog init` in the project folder."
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
        """
        with open_store() as store:
            task = store.add(
                title=title,
                summary=_normalize_summary(summary),
                status=Status(status),
                source=Source.AI,
                agent=_client_name(ctx),
                files=files or [],
                tags=tags or [],
            )
        return task_to_dict(task)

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

    return server


def run_server(start_dir: Path) -> None:
    """Start the MCP server over stdin/stdout (blocks until the client disconnects)."""
    create_server(start_dir).run("stdio")
