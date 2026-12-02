# tasklog (working title)

[日本語版 README](README.ja.md)

<!-- Demo GIF goes here: ![demo](docs/demo.gif) -->

> **Status:** under development. v0.1.0 is not released yet.

- tasklog records each piece of work your AI coding agent (Claude Code) does as a **task**, automatically, through MCP.
- You can list and search those tasks later by keyword or status. Short Japanese words such as 「認証」 work too.
- You can ask in plain words, like "Is the login feature done?", and get an answer backed by real task IDs.

## Installation

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or later. tasklog is not on PyPI yet, so install it from the repository:

```sh
git clone https://github.com/pham2006-ux/tasklog_forEasyDevelop.git
cd tasklog_forEasyDevelop
uv tool install .
```

Check that it works (open a new terminal first):

```sh
tasklog --version
```

If the command is not found, run `uv tool update-shell` and open a new terminal.

## Quick start

Run these in the folder of the project you want to track:

```sh
tasklog init                      # create .tasklog/ and add instructions to CLAUDE.md
tasklog add "Write the README"    # add a task by hand
tasklog list                      # newest first
tasklog search 認証               # keyword search
tasklog done T-0001               # mark as done
```

## Connect to Claude Code

`tasklog init` prints the exact command for your machine. With the installation above it is:

```sh
claude mcp add tasklog -- tasklog mcp
```

Run it **in your project folder**. The server is registered for that project only (the `local` scope).
Then restart Claude Code and check the connection:

```sh
claude mcp list
```

You should see `tasklog: ... ✓ Connected`. From now on, Claude Code records its work with the `add_task` and `update_task` tools, following the instructions that `tasklog init` added to `CLAUDE.md`.

### Windows notes

- Use PowerShell or the VS Code terminal. Run the commands one by one.
- If you run tasklog from a clone with `uv run` instead of `uv tool install`, `tasklog init` prints a command with the full path to Python, for example:

  ```powershell
  claude mcp add tasklog -- "C:\path\to\tasklog\.venv\Scripts\python.exe" -m tasklog mcp
  ```

- To remove the registration: `claude mcp remove tasklog`

## Commands

| Command | What it does |
| --- | --- |
| `tasklog init` | Create `.tasklog/`, add it to `.gitignore`, add instructions to `CLAUDE.md` (asks first), show how to register the MCP server |
| `tasklog add "title"` | Add a task by hand (`-m` summary, `--status`, `-f` file, `-t` tag) |
| `tasklog list [--status S]` | List tasks, newest first |
| `tasklog search WORDS [--status S]` | Search the title, summary, files and tags. Every word must match |
| `tasklog show ID` | Show one task |
| `tasklog done ID` | Mark a task as done |
| `tasklog export [--format md\|json] [-o FILE]` | Export all tasks |
| `tasklog mcp` | Start the MCP server (Claude Code runs this) |

Status is one of `todo`, `in_progress`, `done` (or `all` for filters). IDs look like `T-0001`; `1` also works.

## MCP tools

| Tool | What it does |
| --- | --- |
| `add_task` | Add a task (title, summary, status, files, tags) |
| `update_task` | Change the status and/or summary |
| `search_tasks` | Search by keywords and status |
| `list_tasks` | List tasks, newest first |
| `get_task` | Get one task |

## Data and privacy

- Tasks are stored in `.tasklog/tasklog.db` (SQLite) inside your project. Nothing is sent anywhere, and there is no telemetry.
- `tasklog init` adds `.tasklog/` to `.gitignore`. To share tasks with your team, commit an export instead: `tasklog export --format md -o TASKLOG.md`.

## Development

```sh
uv sync               # install dependencies
uv run pytest         # run the tests
uv run ruff check .   # lint
uv run ruff format .  # format
```

## License

[MIT](LICENSE)
