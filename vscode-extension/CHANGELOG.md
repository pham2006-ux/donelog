# Changelog

## [Unreleased]

### Added

- First version of the donelog extension.
- Sidebar with tasks grouped by status, updated when the task log changes.
- Detail panel for a task, and for answers from *Ask AI*.
- Commands: Ask AI, Search Tasks, Add Task, Mark as Done, Change Status, Export as Markdown, Start donelog in This Folder, Reload.
- English and Japanese user interface.
- Footprint icon: a disc with two footprints cut out of it. The sidebar uses the one-color version; the Marketplace uses a soil-brown version.
- Done tasks that an AI has checked show *Verified* in the sidebar. The detail panel shows the AI check and its note.
- Buttons in the detail panel: Mark as Done, Change Status and Copy ID. File names in the panel open the file; files outside the project folder are never opened.
- The detail panel updates when the task changes.
- *Copy Task ID* in the right-click menu of a task.
- *Check Setup*: a page that checks the task log, `CLAUDE.md` and the connection to Claude Code, with buttons to fix problems. The fixes are in the user's language, and the page checks again after a fix. The empty and error views link to it.
- *Connect Claude Code*: registers donelog with Claude Code for the open folder (both drive-letter spellings on Windows), without questions and without changing `CLAUDE.md`.
- *Add Task* opens a form: title (with a character counter), status, details on several lines, and optional files and tags. After adding, the new task is shown. Enter that confirms Japanese input never sends the form.
- Keyboard shortcuts: `Ctrl+Alt+S` for Search Tasks and `Ctrl+Alt+A` for Ask AI, active only in folders where donelog is set up.
- *Ask AI* shows how many seconds have passed, and that an answer usually takes 10–30 seconds.
- Select several tasks like files in Windows Explorer (click, `Ctrl`+click, `Shift`+click, `Ctrl+A`). Menus act on every selected task.
- Drag tasks onto another status group (or a task in it) to change their status.
- *Edit Task*: the task form opens filled in with the task. Only the boxes the person changed are saved, so text an AI writes meanwhile is kept.
- *Delete Tasks*: deletes the clicked task or the selection after a dialog that lists them. It always asks first.
- Keys in the task list: `F2` edits, `Delete` deletes, `Ctrl+C` copies the IDs (such as `T-0001 T-0003`), `Enter` opens.
- A click on a task opens it but keeps the keyboard focus in the list (like a preview in Explorer), so `Delete` and `F2` work on that one task.
- Undo and Redo: `Ctrl+Alt+Z` undoes the last add, edit, status change or delete made in this window (deleted tasks come back with the same IDs); `Ctrl+Alt+Y` redoes it. Both work wherever the focus is, in folders where donelog is set up. Up to 100 steps, until VS Code closes. A step is not undone if an AI changed the task after it.
- Edit and Delete buttons in the detail panel. Each page of the panel may run only the commands of its own buttons.
- Adding, editing, deleting and changing a status show in the sidebar at once, instead of after a second run of the CLI (about 0.5 s sooner).
