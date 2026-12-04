# donelog for VS Code

See what your AI coding agent (Claude Code) did, right in the sidebar.
[日本語の説明は下にあります](#日本語)

donelog records each piece of work an AI agent does as a **task** (through MCP). This extension shows those tasks in VS Code. The `donelog` command-line tool keeps working too, and both read the same task log.

## Features

- **Tasks in the sidebar**, grouped into *In progress*, *Not started* and *Done*.
- **Live updates**: when Claude Code records a task, the list updates within a few seconds.
- **Details**: click a task to see its summary, changed files, tags and times. Buttons in the panel mark the task as done, change its status or copy its ID, and file names open the file. The panel follows the task when Claude Code updates it.
- **Search** by keywords in titles, summaries, file paths and tags (`Ctrl+Alt+S`).
- **Ask AI** in plain words, such as "Is the login feature done?" (`Ctrl+Alt+A`). The answer cites real task IDs. A counter shows how long it has been thinking (usually 10–30 seconds).
- **Add tasks** by hand in a form, with a title, a status, details on several lines, files and tags. **Mark them as done** with the check button on a task.
- **Change the status** to *Not started*, *In progress* or *Done*, also back from *Done* (the arrow button on a task).
- **Verified**: done tasks that an AI has checked are marked *Verified*. The detail panel shows the AI's check note.
- **Export** all tasks to a Markdown file.
- **One-click setup**: *Start donelog in This Folder* creates `.donelog/` and connects Claude Code.
- **Check Setup**: when nothing appears while Claude Code works, this page finds out why and offers a button to fix it.
- **Copy Task ID** from the right-click menu, handy for asking Claude Code to "fix T-0012".
- **Edit and delete** tasks: the edit form opens filled in, and saves only what you changed. Deleting always asks first.
- **Works like Windows Explorer**: select several tasks with `Ctrl`/`Shift`+click, drag them onto another status group to change their status, and use `F2`, `Delete` and `Ctrl+C` in the list.
- **Undo and Redo**: `Ctrl+Alt+Z` takes back your last add, edit, status change or delete (deleted tasks come back with the same IDs), and `Ctrl+Alt+Y` redoes it, until you close VS Code. If an AI changed a task after your step, nothing is put back, so its work is never lost.

## Requirements

- The `donelog` command-line tool, which needs Python 3.11 or later. Install it with [uv](https://docs.astral.sh/uv/):

  ```sh
  uv tool install donelog
  ```

  The extension finds `donelog` on PATH or in `~/.local/bin`. You can also set its full path in the `donelog.path` setting.
- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview), to record tasks automatically and to use *Ask AI* without extra cost.

## Guide

The [step-by-step guide](https://github.com/pham2006-ux/donelog/blob/main/docs/vscode.md) walks through every button, with screenshots. ([日本語](https://github.com/pham2006-ux/donelog/blob/main/docs/vscode.ja.md))

## Getting started

1. Open your project folder in VS Code.
2. Click the donelog icon in the Activity Bar.
3. Click **Start donelog in This Folder**. Choose whether donelog may add instructions to `CLAUDE.md` (your existing text is kept).
4. Restart Claude Code. From now on, its work appears in the donelog view.

## Commands

| Command | What it does |
| --- | --- |
| donelog: Ask AI (`Ctrl+Alt+A`) | Ask a question about the recorded tasks |
| donelog: Search Tasks (`Ctrl+Alt+S`) | Search by keywords |
| donelog: Add Task | Add a task by hand |
| donelog: Mark as Done | Mark a task as done |
| donelog: Change Status... | Change a task to Not started, In progress or Done (also back from Done) |
| donelog: Export as Markdown | Write all tasks to a Markdown file |
| donelog: Start donelog in This Folder | Set up donelog and connect Claude Code |
| donelog: Check Setup | Check the task log, CLAUDE.md and the connection to Claude Code, with fixes |
| donelog: Connect Claude Code | Register donelog with Claude Code for this folder, without changing CLAUDE.md |
| donelog: Edit Task... (`F2` in the list) | Change a task's title, status, details, files or tags |
| donelog: Delete Tasks (`Delete` in the list) | Delete the selected tasks, after a confirmation |
| donelog: Copy Task ID (`Ctrl+C` in the list) | Copy the selected tasks' IDs, such as `T-0012` |
| donelog: Undo (`Ctrl+Alt+Z`) | Undo your last add, edit, status change or delete |
| donelog: Redo (`Ctrl+Alt+Y`) | Redo the step you undid |
| donelog: Reload | Read the task log again |

## Settings

| Setting | Description |
| --- | --- |
| `donelog.path` | Full path of the `donelog` command. Leave empty to search PATH and `~/.local/bin`. Only the user settings are used, so a repository cannot choose which program runs. |

## Privacy and security

- Tasks are stored in `.donelog/donelog.db` inside your project. Nothing is sent anywhere by the extension.
- *Ask AI* sends your question and up to 100 related tasks to Claude through Claude Code, or to the API you chose in `.donelog/config.json` (Anthropic, OpenAI or Gemini).
- The extension does not run in Restricted Mode, and never runs a `donelog` program from inside the open folder.

## License

MIT

---

## 日本語

AIコーディングエージェント（Claude Code）がした作業を、VS Code のサイドバーで確認できる拡張機能です。

donelog は、AIエージェントがした作業を MCP を通して「タスク」として記録します。この拡張機能は、そのタスクを VS Code の画面に表示します。`donelog` コマンドもそのまま使え、どちらも同じ記録を読みます。

### できること

- サイドバーに、タスクを「作業中」「未着手」「完了」に分けて表示する
- Claude Code がタスクを記録すると、数秒以内に一覧が更新される
- タスクをクリックすると、要約・変更したファイル・タグ・時刻が出る
- タイトル・要約・ファイル名・タグをキーワードで検索する（`Ctrl+Alt+S`）
- 「ログイン機能って終わった？」のように、普通の言葉でAIに質問する（`Ctrl+Alt+A`。実在するタスクIDを根拠に答える）
- 入力画面で、タイトル・状態・何行もの詳細・ファイル・タグを書いてタスクを追加する。タスクの横のチェックボタンで完了にする
- タスクの状態を、未着手・作業中・完了から選んで変える（タスクの横の矢印ボタン。完了から戻すこともできる）
- AIが本当に終わっていると確かめた完了タスクに「確認済み」と出す。詳細画面には、AIの確認メモも出る
- 全タスクを Markdown ファイルに書き出す
- 「このフォルダで donelog を始める」ボタン1つで、`.donelog/` を作り Claude Code とつなぐ
- 詳細画面のボタンで、完了にする・状態を変える・IDをコピーする。ファイル名を押すとそのファイルが開く
- 「セットアップを確認」で、記録されない原因を調べ、直すボタンを出す
- 「AIに聞く」の待ち時間を秒数で表示する（ふつう10〜30秒）
- 登録済みのタスクを編集・削除する。編集は書き換えた欄だけを保存する。削除は必ず確認してから行う
- エクスプローラーと同じ操作：`Ctrl`・`Shift` を押しながらクリックで複数選択、別のグループへドラッグで状態を変える、一覧で `F2`・`Delete`・`Ctrl+C` が使える
- `Ctrl+Alt+Z` を押すと、直前の追加・編集・状態変更・削除を元に戻す（削除したタスクは同じ ID で戻る）。`Ctrl+Alt+Y` でやり直す。VS Code を閉じるまで使える。操作のあとで AI がタスクを書き換えていたら、AI の作業を守るため戻さない

### 必要なもの

- `donelog` コマンド（Python 3.11 以上が必要）。[uv](https://docs.astral.sh/uv/) でインストールします：`uv tool install donelog`
- 自動記録と「AIに聞く」を追加の費用なしで使うための [Claude Code](https://docs.claude.com/en/docs/claude-code/overview)

### ガイド

ボタンごとの使い方は、画像つきの [VS Code 拡張機能ガイド](https://github.com/pham2006-ux/donelog/blob/main/docs/vscode.ja.md) にあります。

### はじめかた

1. 記録したいプロジェクトのフォルダを VS Code で開きます。
2. 左端のアクティビティバーにある donelog のアイコンを押します。
3. 「このフォルダで donelog を始める」を押します。`CLAUDE.md` に指示を追記するかどうかを選べます（今の内容は消えません）。
4. Claude Code を再起動します。これ以降、Claude Code の作業が donelog の一覧に出ます。

### 設定

- `donelog.path`：`donelog` コマンドのフルパス。空のままなら PATH と `~/.local/bin` から探します。ユーザー設定の値だけを使うので、リポジトリ側から実行するプログラムを変えることはできません。
