# Changelog

All notable changes to this project are written in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- The README and the guides now install donelog from PyPI (`uv tool install donelog`, or `pip install donelog`) and the VS Code extension from the Marketplace. They no longer say that donelog is unreleased.
- The hint to reinstall donelog (in `donelog doctor` and `donelog ask`) also shows the pip command.

## [0.2.0] - 2026-12-05

### Added

- `donelog ask` can use the OpenAI API (`"ask_backend": "openai-api"`, key in `DONELOG_OPENAI_API_KEY`) and the Gemini API (`"gemini-api"`, key in `DONELOG_GEMINI_API_KEY`).
- `donelog doctor` checks the package and the key of whichever API is chosen.

### Changed

- The libraries for the Anthropic, OpenAI and Gemini APIs now come with donelog, so the `api` extra is no longer needed (it still installs, and adds nothing).

## [0.1.1] - 2026-12-04

First release on PyPI (`uv tool install donelog`).

### Changed

- The project is now called **donelog** (it was "tasklog", a working title). The command, the `.donelog/` folder, the MCP server name and the `DONELOG_ANTHROPIC_API_KEY` variable use the new name.
- `donelog init` prints the registration command with `--scope local` and the full path of an installed `donelog`, so it does not depend on PATH.
- `add_task` moves on an existing todo or in-progress task with the same title instead of adding a second one. It never moves a task back, keeps the earlier summary, and returns `reused: true`.
- Writes that read a task first (`update`, checks, adding todo tasks) run in one locked transaction, so the CLI, the MCP server and the extension cannot overwrite each other's changes.
- The verified mark is removed when the status, summary or files of a task change.
- The instructions for AI agents (in `CLAUDE.md` and in the MCP server) now put "check first, start, finish" in order, so agents follow them also for small changes.
- Every command starts about 0.25 s sooner: the version is no longer looked up in the package metadata, and `platform` is no longer imported.
- `donelog ask` with the `claude-code` backend runs Claude Code in an empty temporary folder with `--setting-sources user`, so a project's `.claude/settings.json` or `CLAUDE.md` cannot change the request.

### Added

- `--json` for `init`, `add`, `list`, `search`, `show`, `done`, `ask` and `export -o`: one line of JSON with `ok`, `data` or `error` (with an error code).
- `donelog status ID... STATUS`: changes one or more tasks to `todo`, `in_progress` or `done`, also back from done. All or nothing; `--json` returns `results` per task.
- `donelog edit ID`: changes the title, summary, status, files or tags of a task by hand. Options left out keep their value; `--no-files` and `--no-tags` empty the lists.
- `donelog delete ID...`: deletes tasks for good after a question (`--yes` skips it; `--json` needs it). All or nothing; deleted IDs are never reused. The MCP tools have no delete, so AI agents cannot delete tasks.
- `status --json` and `edit --json` also return `before`, the task as it was. A hidden command, `donelog restore`, writes tasks back exactly as they were for the VS Code extension's Undo and Redo. It changes nothing when a task changed in the meantime (error code `conflict`), so an AI's work is never overwritten.
- MCP tool `add_todo_tasks`: registers several todo tasks at once (for example from a requirements document). Titles that already exist are skipped.
- MCP tools `list_unverified_tasks` and `verify_task`: an AI checks whether done tasks are really finished. A confirmed task is marked verified; an unfinished one goes back to in progress with a note. `donelog show` and the Markdown export show the check.
- The task database is upgraded to schema 2 automatically (new columns `verified_at`, `checked_at`, `check_note`). The JSON export has `schema_version: 2`.
- `donelog init --connect-claude`: registers the MCP server with Claude Code (`claude mcp add --scope local`) in the project folder. An existing registration is reported as already connected.
- VS Code extension in `vscode-extension/` (see its own [CHANGELOG](vscode-extension/CHANGELOG.md)).
- `donelog doctor`: checks the project, the task database, the AI settings, `CLAUDE.md`, the `claude` command and the connection to Claude Code, and shows how to fix each problem. Exits with 1 when something must be fixed. `--json` is supported.
- Colors in the terminal: the status is blue (in progress), yellow (todo) or green (done). Set `NO_COLOR` to turn them off; output to a file or another program has no colors.
- `donelog list` ends with the number of tasks per status. Empty results say what to do next (for example how to add the first task).
- `donelog ask` says that an answer usually takes 10–30 seconds.
- Guides for the CLI and the VS Code extension in `docs/`, in English and Japanese.

### Fixed

- Windows: Claude Code keys its project settings by the folder path, and treats `C:\work` and `c:\work` as different folders. Terminals use `C:`, VS Code uses `c:`, so a registration made in a terminal was missing in Claude Code sessions started from VS Code. `donelog init --connect-claude` now registers both spellings.
- The CLI removes control characters and terminal escape sequences from task text before printing it, so a task written by an AI agent cannot change the terminal.

## [0.1.0] - 2026-12-02

First version.

### Added

- `donelog init`: creates `.donelog/`, adds it to `.gitignore`, appends task-logging instructions to `CLAUDE.md` (asks first), and prints the command to register the MCP server with Claude Code.
- Task storage in SQLite (`.donelog/donelog.db`) with a schema version for future migrations.
- CLI commands: `add`, `list`, `search`, `show`, `done`, `export` (Markdown or JSON).
- Keyword search over titles, summaries, file paths and tags. Two-character Japanese words such as 「認証」 are found.
- MCP server (`donelog mcp`) with the tools `add_task`, `update_task`, `search_tasks`, `list_tasks` and `get_task`. The calling agent's name (e.g. `claude-code`) is stored with each task.
- AI search (`donelog ask`) that answers Done / In progress / Not started / Not recorded with evidence task IDs. IDs that are not in the task log are removed.
- Two AI backends: `claude-code` (default, runs `claude -p` within the Claude Pro/Max plan) and `anthropic-api` (optional `api` extra, key in `DONELOG_ANTHROPIC_API_KEY`).
- UTF-8 output on Windows, also when the output goes to a pipe.

[Unreleased]: https://github.com/pham2006-ux/donelog/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/pham2006-ux/donelog/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/pham2006-ux/donelog/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/pham2006-ux/donelog/releases/tag/v0.1.0
