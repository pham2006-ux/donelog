"""Find and set up the `.tasklog/` folder of a project."""

from pathlib import Path

TASKLOG_DIRNAME = ".tasklog"
DB_FILENAME = "tasklog.db"
GITIGNORE_ENTRY = f"{TASKLOG_DIRNAME}/"
CLAUDE_MD_FILENAME = "CLAUDE.md"
CLAUDE_MD_START = "<!-- tasklog:start -->"
CLAUDE_MD_END = "<!-- tasklog:end -->"
CLAUDE_MD_INSTRUCTIONS = f"""{CLAUDE_MD_START}
## Task log (tasklog)

This project records the work done by AI agents with tasklog.
Use the `tasklog` MCP tools every time you work:

- When you start a piece of work, call `add_task` with `status: "in_progress"`,
  a short title (60 characters or fewer) and a one-line summary of the plan.
- When you finish it, call `update_task` with `status: "done"` and a summary of
  what you did as 3 to 5 bullet points.
- If one request contains several pieces of work, record each one as a separate task.
- Put the files you created or changed in `files`, and a few keywords in `tags`.
- When asked whether something is done, use `search_tasks` or `list_tasks` and
  answer only from the recorded tasks.
{CLAUDE_MD_END}"""


class NotInitializedError(Exception):
    def __init__(self, start: Path) -> None:
        super().__init__(
            f"tasklog is not set up in {start} or any parent folder. Run `tasklog init` first."
        )
        self.start = start


def _read_keeping_newlines(path: Path) -> str:
    """Read a text file but keep Windows line endings (CRLF) as they are.

    Returns an empty string when the file does not exist.
    """
    if not path.exists():
        return ""
    return path.read_bytes().decode("utf-8-sig", errors="replace")


def find_project_root(start: Path) -> Path | None:
    """Return the nearest folder (start or a parent) that has `.tasklog/`."""
    current = start.resolve()
    for folder in (current, *current.parents):
        if (folder / TASKLOG_DIRNAME).is_dir():
            return folder
    return None


def db_path_for(project_root: Path) -> Path:
    return project_root / TASKLOG_DIRNAME / DB_FILENAME


def locate_db(start: Path) -> Path:
    """Return the database path for the project that contains `start`."""
    root = find_project_root(start)
    if root is None:
        raise NotInitializedError(start.resolve())
    return db_path_for(root)


def create_tasklog_dir(project_root: Path) -> bool:
    """Create `.tasklog/`. Return False if it already existed."""
    folder = project_root / TASKLOG_DIRNAME
    if folder.is_dir():
        return False
    folder.mkdir(parents=True)
    return True


def add_to_gitignore(project_root: Path) -> bool:
    """Add `.tasklog/` to .gitignore. Return False if it was already there."""
    gitignore = project_root / ".gitignore"
    existing = _read_keeping_newlines(gitignore)
    known = {line.strip().rstrip("/").lstrip("/") for line in existing.splitlines()}
    if TASKLOG_DIRNAME in known:
        return False

    newline = "\r\n" if "\r\n" in existing else "\n"
    lines: list[str] = []
    if existing:
        if not existing.endswith("\n"):
            lines.append("")  # finish the last line of the existing file
        lines.extend(["", "# tasklog data"])
    lines.append(GITIGNORE_ENTRY)
    with gitignore.open("a", encoding="utf-8", newline="") as file:
        file.write(newline.join(lines) + newline)
    return True


def has_claude_md_instructions(project_root: Path) -> bool:
    claude_md = project_root / CLAUDE_MD_FILENAME
    return claude_md.exists() and CLAUDE_MD_START in claude_md.read_text(encoding="utf-8")


def append_claude_md_instructions(project_root: Path) -> None:
    """Append the tasklog instructions to CLAUDE.md, keeping what is already there."""
    claude_md = project_root / CLAUDE_MD_FILENAME
    existing = _read_keeping_newlines(claude_md)
    newline = "\r\n" if "\r\n" in existing else "\n"
    block = CLAUDE_MD_INSTRUCTIONS.replace("\n", newline) + newline
    if existing:
        separator = newline if existing.endswith("\n") else newline * 2
        block = separator + block
    with claude_md.open("a", encoding="utf-8", newline="") as file:
        file.write(block)
