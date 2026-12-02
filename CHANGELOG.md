# Changelog

All notable changes to this project are written in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- The project is now called **donelog** (it was "tasklog", a working title). The command, the `.donelog/` folder, the MCP server name and the `DONELOG_ANTHROPIC_API_KEY` variable use the new name.
- `donelog init` prints the registration command with `--scope local` and the full path of an installed `donelog`, so it does not depend on PATH.
- `add_task` moves on an existing todo or in-progress task with the same title instead of adding a second one. It never moves a task back, keeps the earlier summary, and returns `reused: true`.
- Writes that read a task first (`update`, checks, adding todo tasks) run in one locked transaction, so the CLI, the MCP server and the extension cannot overwrite each other's changes.
- The verified mark is removed when the status, summary or files of a task change.
- The instructions for AI agents (in `CLAUDE.md` and in the MCP server) now put "check first, start, finish" in order, so agents follow them also for small changes.
- `donelog ask` with the `claude-code` backend runs Claude Code in an empty temporary folder with `--setting-sources user`, so a project's `.claude/settings.json` or `CLAUDE.md` cannot change the request.

### Added

- `--json` for `init`, `add`, `list`, `search`, `show`, `done`, `ask` and `export -o`: one line of JSON with `ok`, `data` or `error` (with an error code).
- `donelog status ID STATUS`: changes a task to `todo`, `in_progress` or `done`, also back from done.
- MCP tool `add_todo_tasks`: registers several todo tasks at once (for example from a requirements document). Titles that already exist are skipped.
- MCP tools `list_unverified_tasks` and `verify_task`: an AI checks whether done tasks are really finished. A confirmed task is marked verified; an unfinished one goes back to in progress with a note. `donelog show` and the Markdown export show the check.
- The task database is upgraded to schema 2 automatically (new columns `verified_at`, `checked_at`, `check_note`). The JSON export has `schema_version: 2`.
- `donelog init --connect-claude`: registers the MCP server with Claude Code (`claude mcp add --scope local`) in the project folder. An existing registration is reported as already connected.
- VS Code extension in `vscode-extension/` (see its own [CHANGELOG](vscode-extension/CHANGELOG.md)).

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

[Unreleased]: https://github.com/pham2006-ux/tasklog_forEasyDevelop/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pham2006-ux/tasklog_forEasyDevelop/releases/tag/v0.1.0
