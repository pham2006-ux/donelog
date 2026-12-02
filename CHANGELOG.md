# Changelog

All notable changes to this project are written in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- The project is now called **donelog** (it was "tasklog", a working title). The command, the `.donelog/` folder, the MCP server name and the `DONELOG_ANTHROPIC_API_KEY` variable use the new name.
- `donelog init` prints the registration command with `--scope local` and the full path of an installed `donelog`, so it does not depend on PATH.
- `donelog ask` with the `claude-code` backend runs Claude Code in an empty temporary folder with `--setting-sources user`, so a project's `.claude/settings.json` or `CLAUDE.md` cannot change the request.

### Added

- `--json` for `init`, `add`, `list`, `search`, `show`, `done`, `ask` and `export -o`: one line of JSON with `ok`, `data` or `error` (with an error code).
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
