# donelog VS Code extension guide

[日本語](vscode.ja.md) · [CLI guide](cli.md)

This guide shows how to use donelog **in VS Code**, with buttons instead of commands.
It works the same way in Cursor, an editor based on VS Code.

## What you get

Click the footprints icon on the left, and the tasks appear in the sidebar:

```text
DONELOG: TASKS                    💬  🔍  ＋  ⟳  ⊟  …
 ▾ In progress (1)
    ⟳ T-0002  Add tests                     2026-12-03 09:40   ✓ ⇄
 ▾ Not started (1)
    ○ T-0001  Build the login page          2026-12-03 09:15
 ▾ Done (1)
    ● T-0003  Write the README   Verified · 2026-12-03 10:00
```

The icons look a little different on screen; the layout is the same.
Click a task to see its details in the editor.

![The task detail panel (dark theme)](images/vscode-task-detail.png)

## Contents

1. [Extension or CLI?](#1-extension-or-cli)
2. [Requirements](#2-requirements)
3. [Install](#3-install)
4. [Getting started](#4-getting-started)
5. [Reading the sidebar](#5-reading-the-sidebar)
6. [Buttons and menus](#6-buttons-and-menus)
7. [The task detail panel](#7-the-task-detail-panel)
8. [Search and Ask AI](#8-search-and-ask-ai)
9. [Add, edit, delete, undo, export](#9-add-edit-delete-undo-export)
10. [Check Setup](#10-check-setup)
11. [Settings](#11-settings)
12. [Troubleshooting](#12-troubleshooting)
13. [Privacy and security](#13-privacy-and-security)

## 1. Extension or CLI?

| | Extension (this guide) | CLI |
| --- | --- | --- |
| Where | The sidebar of VS Code or Cursor | A terminal |
| How | Click buttons | Type commands |
| Good for | Browsing; not having to remember commands | Fast work; scripts |

Both read and write the same task log (`.donelog/donelog.db`).
The extension runs the `donelog` command in the background, so install the CLI first.

## 2. Requirements

- **The `donelog` command.** See [Install in the CLI guide](cli.md#3-install).
- **Claude Code**, so that the AI records its work by itself.
- **VS Code 1.90 or later**, or Cursor.

## 3. Install

Install the extension from the [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=pham2006-ux.donelog), or open the Extensions view in VS Code (`Ctrl+Shift+X`), search for "donelog" and click **Install**. From a terminal:

```powershell
code --install-extension pham2006-ux.donelog
```

For Cursor, build it from the repository (Node.js 20 or later):

```powershell
cd vscode-extension
npm ci
npx vsce package --no-dependencies
cursor --install-extension donelog-0.1.0.vsix
```

Restart VS Code. A circle with two footprints appears in the Activity Bar (the bar on the far left).

## 4. Getting started

1. Open your project folder in VS Code (*File* → *Open Folder*).
2. Click the footprints icon.
3. Click **Start donelog in This Folder**.
4. Choose whether donelog may add instructions to `CLAUDE.md`. Usually choose **Start and Update CLAUDE.md**.
5. When "donelog is ready" appears, restart Claude Code.

From now on, Claude Code's work appears in the sidebar within seconds.
To check the setup, open the donelog view with the footprints icon, click the `…` at the right end of its top row (next to ⊟), then **Check Setup**. Every line should have a `✓`.

> If a chat or another panel is open on the right side of the window, it has its own `…`. Use the one above the donelog list on the left.

## 5. Reading the sidebar

| Icon | Group | Meaning |
| --- | --- | --- |
| ⟳ (blue) | In progress | Someone is working on it |
| ○ (yellow) | Not started | Nobody has started it |
| ● (green) | Done | Finished |

- Each line shows the task ID, the title and the last update.
- **Verified** marks a done task that an AI checked and found really finished.
- Hover over a task to see its summary and check note.

## 6. Buttons and menus

**At the top of the sidebar**

| Button | Name | What it does |
| --- | --- | --- |
| 💬 | Ask AI | Answers a question in plain words from the task log |
| 🔍 | Search Tasks | Finds tasks by keywords |
| ＋ | Add Task | Adds a task by hand |
| ⟳ | Reload | Reads the task log again |
| ⊟ | Collapse All | Closes all groups (a built-in VS Code button) |
| … | More | Opens a menu with Export as Markdown, Start donelog in This Folder and Check Setup |

In a narrow sidebar the title is shortened, for example to "D…". The buttons stay the same.

**Next to a task** (shown on hover)

| Button | Name | What it does |
| --- | --- | --- |
| ✓ | Mark as Done | Only on open tasks |
| ⇄ | Change Status... | Not started, In progress or Done, also back from Done |

**Right-click a task** for Mark as Done, Change Status..., **Copy Task ID**, **Edit Task...** (when one task is selected) and **Delete Tasks**. A copied ID is handy when you ask Claude Code to "fix T-0012".

**Select several tasks** the way you select files in Windows Explorer:

| Action | Selects |
| --- | --- |
| Click | That task only |
| `Ctrl` + click | Adds or removes one task |
| `Shift` + click | Every task from the last one you clicked to this one |
| `Ctrl + A` | Every visible task |

Right-click one of the selected tasks, and the menu acts on all of them: select three and choose **Delete Tasks** to delete all three. Right-click a task outside the selection, and only that task is used. The menu cannot show the number of tasks; the delete confirmation does ("Delete 3 tasks?").

**Drag tasks between groups** to change their status, like moving files between folders. Drop a task on the **Done** group (or on any task in it) to mark it done. Drag several selected tasks to move them all. The status bar then says, for example, "Moved 2 task(s) to “Done”."

**Keyboard shortcuts** work from anywhere in VS Code:

| Keys | What it does | To remember |
| --- | --- | --- |
| `Ctrl + Alt + S` | Search Tasks | **S**earch |
| `Ctrl + Alt + A` | Ask AI | **A**sk |
| `Ctrl + Alt + Z` | Undo your last step | The usual Undo key, `Ctrl + Z`, plus Alt |
| `Ctrl + Alt + Y` | Redo the step you undid | The usual Redo key, `Ctrl + Y`, plus Alt |

After you click a task in the list, these keys work too. The click also opens the task, but the keys still go to the list:

| Keys | What it does |
| --- | --- |
| `Enter` | Opens the selected task |
| `F2` | Edits the selected task |
| `Delete` (`Cmd + Backspace` on a Mac) | Deletes the selected tasks, after a confirmation |
| `Ctrl + C` | Copies the IDs of the selected tasks, such as `T-0001 T-0003` |
| `Ctrl + A` | Selects every task |

They work only in folders where donelog is set up. To change them, press `Ctrl + K`, then `Ctrl + S`, and search for `donelog`.

**Command Palette:** press `Ctrl + Shift + P` and type `donelog`.

## 7. The task detail panel

![The task detail panel (dark theme)](images/vscode-task-detail.png)

- The buttons at the top: **Mark as Done**, **Change Status...**, **Edit**, **Copy ID**, **Delete**.
- Click a file name to open the file. Files outside the project folder are never opened.
- **Check note** is what an AI found when it checked the task and it was not finished.
- When Claude Code updates the task, the open panel updates by itself.

## 8. Search and Ask AI

**Search:** click 🔍 (or press `Ctrl + Alt + S`), type keywords such as `login`, press Enter, and pick a task. With several words, only tasks that contain all of them are shown.

**Ask AI:** click 💬 (or press `Ctrl + Alt + A`) and type a question such as `Is the login feature done?`.

- The notification counts the seconds: "12 s (it usually takes 10–30 s)".
- The answer is Done, In progress, Not started or Not recorded, with the tasks it is based on. Click a task ID to open it.
- Click **Cancel** on the notification to stop.

## 9. Add, edit, delete, undo, export

- **Add:** click ＋. The *Add Task* form opens in the editor:

  ![The Add Task form (dark theme)](images/vscode-add-task.png)

  Type a **title** (up to 60 characters; the counter shows how many), choose a **status**, and write the **details**: what was done or what to do, on as many lines as you like. Under **Files and tags (optional)**, put one file per line and separate tags with commas. Click **Add** or press `Ctrl + Enter`. The form closes and the new task opens.
  Enter in the title moves to the details, so a task is never added half-written. A problem, such as an empty title, is shown in red, and what you typed is kept.
- **Edit:** right-click a task and choose **Edit Task...** (or select it and press `F2`, or click **Edit** in the detail panel). The same form opens with the task's current title, status, details, files and tags. Change what you need and click **Save** or press `Ctrl + Enter`.
  An emptied box clears that field. Saving without changes says "T-0012 has no changes." The Verified mark is removed when the details, status or files change; a new title or new tags keep it.
- **Delete:** right-click and choose **Delete Tasks** (or select tasks and press `Delete`, or click **Delete** in the detail panel). A dialog lists the tasks and asks first:

  ```text
  Delete 3 tasks?

  T-0004  Build the login page
  T-0007  Add tests
  T-0009  Write the README

  Until you close VS Code, Ctrl+Alt+Z brings them back.
  ```

  Until you close VS Code, `Ctrl + Alt + Z` brings deleted tasks back (see **Undo** below). After that they are gone for good; there is no recycle bin. A deleted ID is never given to a new task. The detail panel and edit form of a deleted task close by themselves. AI agents cannot delete tasks: the MCP tools have no delete, so only people can.
- **Undo and redo:** press `Ctrl + Alt + Z` (`Ctrl + Option + Z` on a Mac) to undo your last step: adding, editing, changing the status (dragging too) or deleting. It works wherever you are: the list, the detail panel or an editor. Press it again for the step before. `Ctrl + Alt + Y` redoes what you undid. The status bar says what happened, such as "Undone: deleting 3 tasks". The Command Palette has **donelog: Undo** and **donelog: Redo** too.
  - Deleted tasks come back with the same IDs and times.
  - Up to 100 steps are kept, until you close VS Code.
  - Only your own steps in this window can be undone, not what an AI agent did.
  - If an AI changed a task after your step, donelog puts nothing back, so the AI's work is never lost. An error message says so, and that step leaves the undo history.
  - A new step after an undo clears what could be redone, as in a text editor.
- **Change status:** click ⇄ next to a task, or drag it to another group. Use it to undo a wrong Done, too.
- **Export:** `…` → **Export as Markdown**, then choose where to save. All tasks go into one file, for sharing with a team.

## 10. Check Setup

If Claude Code works but nothing appears, use this first: `…` → **Check Setup**.

![The Check Setup page (dark theme)](images/vscode-setup-check.png)

- `✓` is fine, `!` is a warning, `✗` must be fixed.
- Each problem shows how to fix it, often with a button such as **Connect Claude Code**.
- **Connect Claude Code** connects right away, without questions, and leaves `CLAUDE.md` alone.
- After a fix with a button, the page checks again by itself. After a fix by hand, click **Check Again**.
- It asks Claude Code about the connection, which takes a few seconds.

When there are no tasks yet, the sidebar also offers **Check Setup**.

## 11. Settings

| Setting | Meaning |
| --- | --- |
| `donelog.path` | Full path of the `donelog` command. Leave empty to find it automatically |

Set it only if `donelog` is not found, for example `C:\Users\you\.local\bin\donelog.exe`.
Only the user settings are used, never the settings of an opened folder, so a repository cannot make the extension run its own program.

## 12. Troubleshooting

**"The donelog command was not found."** Click **Install donelog** if you have not installed the CLI. If you have, restart VS Code. If it still appears, set `donelog.path` and click **Reload**.

**"donelog is not set up in this folder yet."** Click **Start donelog in This Folder**.

**Claude Code works, but nothing appears.**

1. Click **Check Setup** and fix the `✗` items.
2. Restart Claude Code.

On Windows, a donelog registered from a terminal can be invisible to Claude Code in VS Code, because Claude Code treats `C:` and `c:` as different folders. **Connect Claude Code** on the Check Setup page registers both. So does `donelog: Connect Claude Code` in the Command Palette (`Ctrl + Shift + P`).

**"Asking the AI..." does not finish.** Answers usually take 10–30 seconds; as long as the seconds go up, it is working. After about 2 minutes it stops with an error. Click **Cancel** to stop sooner. If it keeps failing, run `claude -p "hello"` in a terminal to check that Claude Code itself works.

**A shortcut does nothing.** VS Code ignores shortcuts while an input method (IME) is still converting text, such as Japanese with an underline. Press Enter or Esc first. When the cursor is in the terminal, the keys may go to the terminal instead; click the editor first. To see where a key goes, run *Developer: Toggle Keyboard Shortcuts Troubleshooting* from the Command Palette.

**`Delete` or `F2` does nothing.** Click a task in the list first: keys go to the place you clicked last. When the cursor is in the filter box above the list, the keys edit that text instead.

**"Nothing to undo."** There is no step left to undo in this window.

**"A task was changed after that step... nothing was put back."** Someone, usually an AI agent, changed the task after your step. donelog does not overwrite that work, and the next `Ctrl + Alt + Z` goes to the step before. If you still want an old value back, edit the task with `F2`.

**Nothing works (Restricted Mode).** The extension is off in Restricted Mode, which VS Code uses for folders you have not trusted. Trust the folder to turn it on.

## 13. Privacy and security

- Tasks are stored in `.donelog/donelog.db` inside your project. The extension sends nothing anywhere.
- Only **Ask AI** sends your question and up to 100 related tasks to Claude.
- Task text is written by AI agents, so the detail panel runs no scripts at all.
- Buttons in the panel can only run donelog's own commands.
- Deleting always asks first, wherever you start it.
