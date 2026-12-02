# Changelog

All notable changes to this project are written in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-02

First version.

### Added

- `tasklog init`: creates `.tasklog/`, adds it to `.gitignore`, appends task-logging instructions to `CLAUDE.md` (asks first), and prints the command to register the MCP server with Claude Code.
- Task storage in SQLite (`.tasklog/tasklog.db`) with a schema version for future migrations.
- CLI commands: `add`, `list`, `search`, `show`, `done`, `export` (Markdown or JSON).
- Keyword search over titles, summaries, file paths and tags. Two-character Japanese words such as 「認証」 are found.
- MCP server (`tasklog mcp`) with the tools `add_task`, `update_task`, `search_tasks`, `list_tasks` and `get_task`. The calling agent's name (e.g. `claude-code`) is stored with each task.
- AI search (`tasklog ask`) that answers Done / In progress / Not started / Not recorded with evidence task IDs. IDs that are not in the task log are removed.
- Two AI backends: `claude-code` (default, runs `claude -p` within the Claude Pro/Max plan) and `anthropic-api` (optional `api` extra, key in `TASKLOG_ANTHROPIC_API_KEY`).
- UTF-8 output on Windows, also when the output goes to a pipe.

[Unreleased]: https://github.com/pham2006-ux/tasklog_forEasyDevelop/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pham2006-ux/tasklog_forEasyDevelop/releases/tag/v0.1.0
