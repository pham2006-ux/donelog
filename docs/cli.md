# donelog CLI guide

[日本語](cli.ja.md) · [VS Code extension guide](vscode.md)

This guide shows how to use donelog in a **terminal**: the window where you type commands.
On Windows, use PowerShell or the terminal panel in VS Code.

## What you get

`donelog list` shows the work your AI agent did, as tasks:

```text
T-0003  done         Write the README                          2026-12-03 10:00
T-0002  in_progress  Add tests                                 2026-12-03 09:40
T-0001  todo         Build the login page                      2026-12-03 09:15

3 tasks: 1 in_progress, 1 todo, 1 done
```

- The columns are: task ID, status, title, last update.
- The last line counts the tasks by status.
- In a real terminal the status is colored: blue for in progress, yellow for not started, green for done.

## Contents

1. [CLI or VS Code extension?](#1-cli-or-vs-code-extension)
2. [Words used here](#2-words-used-here)
3. [Install](#3-install)
4. [Start in a project](#4-start-in-a-project)
5. [See and find tasks](#5-see-and-find-tasks)
6. [Add, edit and delete tasks](#6-add-edit-and-delete-tasks)
7. [Ask the AI](#7-ask-the-ai)
8. [Export](#8-export)
9. [Check the setup](#9-check-the-setup)
10. [Troubleshooting](#10-troubleshooting)
11. [Command reference](#11-command-reference)

## 1. CLI or VS Code extension?

| | CLI (this guide) | VS Code extension |
| --- | --- | --- |
| Where | A terminal | The sidebar in VS Code |
| How | Type commands | Click buttons |
| Good for | Fast work if you know the commands; scripts | Browsing the list; not having to remember commands |
| Needs | The `donelog` command | The `donelog` command and the extension |

Both read and write the same task log (`.donelog/donelog.db`).
A task you add in the terminal appears in the VS Code sidebar within seconds.

The extension runs the CLI in the background, so install the CLI first even if you only use the extension.

## 2. Words used here

| Word | Meaning |
| --- | --- |
| Command | What you type in the terminal, such as `donelog list` |
| Option | A setting after a command, starting with `--` or `-`, such as `--status done` |
| Task | One piece of work, with a title, a status, a summary and more |
| Task ID | The number of a task, such as `T-0001`. Commands also accept just `1` |
| Status | `todo` (not started), `in_progress` or `done` |
| Claude Code | An AI coding agent. It records its work in donelog |
| MCP | A standard way for AI agents to call outside tools. Claude Code calls donelog through it |
| CLAUDE.md | Instructions that Claude Code reads before it works, kept in the project folder |

## 3. Install

We recommend [uv](https://docs.astral.sh/uv/getting-started/installation/), a tool that installs Python programs. It also gets Python 3.11 or later for you, and keeps donelog apart from your other Python packages.

donelog is on [PyPI](https://pypi.org/project/donelog/) (the place where Python programs are published). Run:

```powershell
uv tool install donelog
```

No uv? If you already have Python 3.11 or later, pip works too:

```powershell
pip install donelog
```

Open a **new** terminal and check:

```powershell
donelog --version
```

```text
donelog 0.2.0
```

> **`donelog` is not found?** With uv, run `uv tool update-shell`, then open the terminal again. With pip, add Python's `Scripts` folder to PATH, or type `python -m donelog` instead of `donelog`.

## 4. Start in a project

Run this once in the project folder you want to record:

```powershell
donelog init --connect-claude
```

It does four things:

1. Creates `.donelog/`, where the tasks are stored.
2. Adds `.donelog/` to `.gitignore`, so the log stays out of Git.
3. Adds instructions to `CLAUDE.md` so that Claude Code records its work. It asks first and keeps your text.
4. Registers donelog with Claude Code (with `--connect-claude`).

Then restart Claude Code. From now on, its work is recorded.

Check that everything is ready; every line should start with `✓`:

```powershell
donelog doctor
```

> **On Windows:** Claude Code treats `C:\work` and `c:\work` as two different folders.
> Terminals use `C:`, VS Code uses `c:`. `donelog init --connect-claude` registers both.

## 5. See and find tasks

### List: `donelog list`

Shows up to 50 tasks, newest first.

| Option | What it does | Example |
| --- | --- | --- |
| `--status` (`-s`) | Only one status | `donelog list -s in_progress` |
| `--limit` (`-n`) | How many to show; `0` shows all | `donelog list -n 0` |

### Search: `donelog search`

```powershell
donelog search login
```

- Looks in titles, summaries, file names and tags.
- Two-character Japanese words such as 認証 work too.
- With several words, only tasks that contain **all** of them are shown.

### Details: `donelog show`

```powershell
donelog show 4
```

```text
T-0004  Build the login page

Status:     todo
Source:     human
Created:    2026-12-03 10:26
Updated:    2026-12-03 10:26
Completed:  -
Verified:   -
Files:      src/login.tsx
Tags:       auth

Summary:
- Added the form
```

- `Source` says who recorded the task: a person (`human`) or an AI (`ai`).
- `Verified` is when an AI checked that the done task is really finished.
- When an AI check found a problem, a `Check note` follows at the end.

## 6. Add, edit and delete tasks

```powershell
donelog add "Build the login page" -m "- Added the form" -f src/login.tsx -t auth
donelog done 4
donelog status 4 in_progress
```

```text
Added T-0004: Build the login page
Marked T-0004 as done: Build the login page
Changed T-0004 to in_progress: Build the login page
```

| `add` option | What it does |
| --- | --- |
| `-m` | Summary: what was done |
| `--status` | First status; `todo` if left out |
| `-f` | A changed file; repeat for more |
| `-t` | A tag; repeat for more |

Titles can have up to 60 characters. `status` accepts only `todo`, `in_progress` and `done`.

**Several tasks at once.** List the IDs, then the status: `donelog status 2 3 done`. If one ID is missing, nothing changes.

**Edit a task** with `donelog edit`. Only the options you give change; the rest stays.

```powershell
donelog edit 4 --title "Build the login page (desktop)" -m "- Added the form"
```

```text
Edited T-0004: Build the login page (desktop)
```

| `edit` option | What it does |
| --- | --- |
| `--title` | New title (up to 60 characters) |
| `-m` | New summary; `-m ""` empties it |
| `--status` | New status |
| `-f` | Replaces the files with these; repeat for more |
| `--no-files` | Removes all files |
| `-t` | Replaces the tags with these; repeat for more |
| `--no-tags` | Removes all tags |

Without changes it prints `T-0004 is unchanged.` The Verified mark is removed when the summary, status or files change.

**Delete tasks** with `donelog delete`. **This cannot be undone.**

```powershell
donelog delete 2 3
```

```text
  T-0002  Add tests
  T-0003  Write the README
Delete 2 tasks? This cannot be undone. [y/N]:
```

Type `y` and press Enter to delete; just Enter keeps them. Add `--yes` (`-y`) to skip the question (`--json` needs it, because JSON mode never asks). If one ID is missing, nothing is deleted. A deleted ID is never given to another task. AI agents cannot delete tasks: the MCP tools have no delete.

## 7. Ask the AI

```powershell
donelog ask "Is the login feature done?"
```

```text
Answer: Done
The login page was built in T-0003, and T-0007 added its tests.

Evidence:
  T-0003  done         Build the login page                      2026-12-02 14:36
  T-0007  done         Add login tests                           2026-12-02 15:10
```

- The answer is `Done`, `In progress`, `Not started` or `Not recorded`.
- `Evidence` lists the tasks the answer is based on. Only IDs that exist are shown.
- An answer **usually takes 10–30 seconds**.
- Your question and up to 100 related tasks are sent to Claude.

Which AI answers is set in `.donelog/config.json`: `claude-code` (default, within your Claude plan), or one of the pay-per-use APIs: `anthropic-api` (key in `DONELOG_ANTHROPIC_API_KEY`), `openai-api` (`DONELOG_OPENAI_API_KEY`) or `gemini-api` (`DONELOG_GEMINI_API_KEY`). See the [README](../README.md#choosing-the-ai-backend).

## 8. Export

```powershell
donelog export -o DONELOG.md
```

`-f json` writes JSON instead. Without `-o`, the export goes to the screen.

## 9. Check the setup

If Claude Code works but nothing is recorded, run this first:

```powershell
donelog doctor
```

```text
donelog 0.2.0, Python 3.11.9

✓ Project        Using C:\work\app\.donelog
✓ Task database  21 tasks recorded. 3 done tasks not checked by an AI yet.
✓ AI search      `donelog ask` uses Claude Code (no extra cost).
✓ CLAUDE.md      CLAUDE.md tells Claude Code to record its work.
✓ Claude Code    Found C:\Users\you\AppData\Roaming\npm\claude.cmd
✗ Connection     donelog is not connected to Claude Code in this folder, so Claude Code cannot record tasks.
                 → Run `donelog init --connect-claude` in this folder, then restart Claude Code.

1 problem found. Fix the ✗ items first, then run `donelog doctor` again.
```

- `✓` is fine, `!` is a warning, `✗` must be fixed. The fix follows `→`.
- It asks Claude Code about the connection, which takes a few seconds.
- The exit code is `1` when there is a `✗`, so scripts can use it.

| Check | What it looks at |
| --- | --- |
| Project | donelog is set up in this folder or a parent |
| Task database | The task log can be read |
| AI search | `.donelog/config.json` is valid |
| AI API | Only for an API backend: its package and its key (never shown) |
| CLAUDE.md | The recording instructions are there |
| Claude Code | The `claude` command exists |
| Connection | Claude Code has donelog registered for this folder, in every spelling |

## 10. Troubleshooting

**`donelog` is not found.** With uv, run `uv tool update-shell` and open a new terminal. `uv tool list` should list donelog. With pip, add Python's `Scripts` folder to PATH, or use `python -m donelog`.

**`donelog is not set up in ...`.** Go to the project folder (`cd path\to\project`) and run `donelog init`.

**Claude Code does not record anything.**

1. Run `donelog doctor` and fix the `✗` items.
2. Restart Claude Code.
3. `claude mcp list` should show `donelog ... ✓ Connected`.

On Windows, sessions started from VS Code may miss donelog because of the drive letter (`C:` and `c:`). Running `donelog init --connect-claude` again fixes it.

**`donelog ask` does not finish.** Answers usually take 10–30 seconds. After 2 minutes without an error, stop it with `Ctrl + C` and try again. Check that Claude Code itself works with `claude -p "hello"`.

**No colors, please.** Set the `NO_COLOR` environment variable (`$env:NO_COLOR = "1"` in PowerShell). Output sent to a file or another program never has colors.

## 11. Command reference

| Command | What it does |
| --- | --- |
| `donelog init [--connect-claude] [-y]` | Set up this folder. `-y` updates CLAUDE.md without asking |
| `donelog add "Title" [-m summary] [--status S] [-f file] [-t tag]` | Add a task by hand |
| `donelog list [-s status] [-n count]` | List tasks, newest first |
| `donelog search words... [-s status] [-n count]` | Search by keywords |
| `donelog show ID` | Show one task |
| `donelog done ID` | Mark a task as done |
| `donelog status ID... STATUS` | Change the status of one or more tasks |
| `donelog edit ID [--title TITLE] [-m SUMMARY] [--status STATUS] [-f FILE] [-t TAG]` | Change what a task says |
| `donelog delete ID... [-y]` | Delete tasks (asks first; cannot be undone) |
| `donelog ask "question" [-b claude-code\|anthropic-api\|openai-api\|gemini-api]` | Ask the AI |
| `donelog export [-f md\|json] [-o file]` | Export all tasks |
| `donelog doctor` | Check the setup |
| `donelog mcp` | Start the MCP server (Claude Code runs this; you never type it) |
| `donelog --version` | Show the version |
| `donelog COMMAND --help` | Show help for a command |

Most commands accept `--json` and then print one line of JSON. The VS Code extension reads it. The format is in the [README](../README.md#json-output-for-scripts-and-editors).
