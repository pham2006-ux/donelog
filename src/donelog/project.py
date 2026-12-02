"""Find and set up the `.donelog/` folder of a project."""

from pathlib import Path

DONELOG_DIRNAME = ".donelog"
DB_FILENAME = "donelog.db"
GITIGNORE_ENTRY = f"{DONELOG_DIRNAME}/"
CLAUDE_MD_FILENAME = "CLAUDE.md"
CLAUDE_MD_START = "<!-- donelog:start -->"
CLAUDE_MD_END = "<!-- donelog:end -->"
CLAUDE_MD_INSTRUCTIONS = f"""{CLAUDE_MD_START}
## Task log (donelog)

This project records the work done by AI agents with donelog.
Use the `donelog` MCP tools every time you change files, even for a small change.
Do these steps in this order:

1. **Check first.** Before your first change in a session, call
   `list_unverified_tasks`. For each done task it returns, look at the code (and
   run the tests, if any) to see whether the work is really finished, and report
   it with `verify_task`. If it is not finished, use `"not_done"`, tell the user
   what is wrong, and ask for permission before fixing it.
2. **Start.** Call `add_task` with `status: "in_progress"`, a short title (60
   characters or fewer) and a one-line summary of the plan. If the work is
   already a `todo` task, set that task to `"in_progress"` with `update_task`
   instead of adding a new one.
3. **Finish.** Call `update_task` with `status: "done"` and a summary of what you
   did as 3 to 5 bullet points.

Also:

- If one request contains several pieces of work, record each one as a separate task.
- Put the files you created or changed in `files`, and a few keywords in `tags`.
- When you are given a requirements document or a list of things to do, split it
  into tasks, show the list first, and register it with `add_todo_tasks` only
  after the user agrees.
- When asked whether something is done, use `search_tasks` or `list_tasks` and
  answer only from the recorded tasks.
{CLAUDE_MD_END}"""


class NotInitializedError(Exception):
    def __init__(self, start: Path) -> None:
        super().__init__(
            f"donelog is not set up in {start} or any parent folder. Run `donelog init` first."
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
    """Return the nearest folder (start or a parent) that has `.donelog/`."""
    current = start.resolve()
    for folder in (current, *current.parents):
        if (folder / DONELOG_DIRNAME).is_dir():
            return folder
    return None


def db_path_for(project_root: Path) -> Path:
    return project_root / DONELOG_DIRNAME / DB_FILENAME


def locate_db(start: Path) -> Path:
    """Return the database path for the project that contains `start`."""
    root = find_project_root(start)
    if root is None:
        raise NotInitializedError(start.resolve())
    return db_path_for(root)


def create_donelog_dir(project_root: Path) -> bool:
    """Create `.donelog/`. Return False if it already existed."""
    folder = project_root / DONELOG_DIRNAME
    if folder.is_dir():
        return False
    folder.mkdir(parents=True)
    return True


def add_to_gitignore(project_root: Path) -> bool:
    """Add `.donelog/` to .gitignore. Return False if it was already there."""
    gitignore = project_root / ".gitignore"
    existing = _read_keeping_newlines(gitignore)
    known = {line.strip().rstrip("/").lstrip("/") for line in existing.splitlines()}
    if DONELOG_DIRNAME in known:
        return False

    newline = "\r\n" if "\r\n" in existing else "\n"
    lines: list[str] = []
    if existing:
        if not existing.endswith("\n"):
            lines.append("")  # finish the last line of the existing file
        lines.extend(["", "# donelog data"])
    lines.append(GITIGNORE_ENTRY)
    with gitignore.open("a", encoding="utf-8", newline="") as file:
        file.write(newline.join(lines) + newline)
    return True


def has_claude_md_instructions(project_root: Path) -> bool:
    return CLAUDE_MD_START in _read_keeping_newlines(project_root / CLAUDE_MD_FILENAME)


def append_claude_md_instructions(project_root: Path) -> None:
    """Append the donelog instructions to CLAUDE.md, keeping what is already there."""
    claude_md = project_root / CLAUDE_MD_FILENAME
    existing = _read_keeping_newlines(claude_md)
    newline = "\r\n" if "\r\n" in existing else "\n"
    block = CLAUDE_MD_INSTRUCTIONS.replace("\n", newline) + newline
    if existing:
        separator = newline if existing.endswith("\n") else newline * 2
        block = separator + block
    with claude_md.open("a", encoding="utf-8", newline="") as file:
        file.write(block)
