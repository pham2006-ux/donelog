# tasklog（仮称）

[English README](README.md)

<!-- 動作の様子のGIFをここに置く: ![demo](docs/demo.gif) -->

> **状態：** 開発中です。v0.1.0 はまだ公開していません。

- tasklog は、AIコーディングエージェント（Claude Code）がした作業を、MCP を通して自動で「タスク」として記録します。
- 記録したタスクは、あとからキーワードや状態で探せます。「認証」のような2文字の日本語でも見つかります。
- 「ログイン機能って終わった？」のように普通の言葉で質問すると、実在するタスクのIDを根拠にして答えます。

## インストール

[uv](https://docs.astral.sh/uv/) と Python 3.11 以上が必要です。まだ PyPI には公開していないので、リポジトリからインストールします。

```powershell
git clone https://github.com/pham2006-ux/tasklog_forEasyDevelop.git
cd tasklog_forEasyDevelop
uv tool install .
```

新しいターミナルを開いて、動くか確かめます。

```powershell
tasklog --version
```

`tasklog` が見つからないと出たら、`uv tool update-shell` を実行してから、ターミナルを開き直してください。

## はじめかた

記録したいプロジェクトのフォルダで、次を実行します。

```powershell
tasklog init                      # .tasklog/ を作り、CLAUDE.md に指示を追記する
tasklog add "READMEを書く"        # 手でタスクを追加する
tasklog list                      # 新しい順に一覧を出す
tasklog search 認証               # キーワードで探す
tasklog done T-0001               # 完了にする
```

## Claude Code に登録する

`tasklog init` の最後に、お使いのPCに合わせたコマンドが表示されます。上の方法でインストールした場合は、次のコマンドです。

```powershell
claude mcp add tasklog -- tasklog mcp
```

**記録したいプロジェクトのフォルダで** 実行してください。登録はそのプロジェクトだけに効きます（`local` スコープ）。
そのあと Claude Code を再起動して、つながったか確かめます。

```powershell
claude mcp list
```

`tasklog: ... ✓ Connected` と出れば成功です。これ以降、Claude Code は `CLAUDE.md` の指示に従って、`add_task` と `update_task` で作業を記録します。

### Windows での注意

- PowerShell か VS Code のターミナルを使い、コマンドは1つずつ実行してください。
- `uv tool install` ではなく、クローンしたフォルダで `uv run` を使っている場合は、`tasklog init` が Python のフルパス入りのコマンドを表示します。例：

  ```powershell
  claude mcp add tasklog -- "C:\path\to\tasklog\.venv\Scripts\python.exe" -m tasklog mcp
  ```

- 登録を消すとき：`claude mcp remove tasklog`

## コマンド一覧

| コマンド | 内容 |
| --- | --- |
| `tasklog init` | `.tasklog/` を作り、`.gitignore` に追加し、`CLAUDE.md` に指示を追記し（先に確認します）、MCP の登録方法を表示する |
| `tasklog add "タイトル"` | 手でタスクを追加する（`-m` 要約、`--status` 状態、`-f` ファイル、`-t` タグ） |
| `tasklog list [--status S]` | 新しい順に一覧を出す |
| `tasklog search 語 [--status S]` | タイトル・要約・ファイル名・タグから探す。すべての語を含むものが出る |
| `tasklog show ID` | 1件の詳細を出す |
| `tasklog done ID` | 完了にする |
| `tasklog export [--format md\|json] [-o ファイル]` | 全タスクを書き出す |
| `tasklog mcp` | MCP サーバーを起動する（Claude Code が使う） |

状態は `todo`（未着手）・`in_progress`（作業中）・`done`（完了）のどれかです。絞り込みでは `all`（すべて）も使えます。IDは `T-0001` の形ですが、`1` だけでも通じます。

## MCP の道具

| 道具 | 内容 |
| --- | --- |
| `add_task` | タスクを追加する（タイトル・要約・状態・ファイル・タグ） |
| `update_task` | 状態や要約を更新する |
| `search_tasks` | キーワードと状態で探す |
| `list_tasks` | 新しい順に一覧を返す |
| `get_task` | 1件の詳細を返す |

## データとプライバシー

- タスクは、プロジェクトの中の `.tasklog/tasklog.db`（SQLite）に保存します。どこにも送信しません。利用状況の送信（テレメトリ）もしません。
- `tasklog init` は `.tasklog/` を `.gitignore` に追加します。チームと共有したいときは、書き出したファイルをコミットしてください：`tasklog export --format md -o TASKLOG.md`

## 開発

```powershell
uv sync               # 必要なライブラリを入れる
uv run pytest         # テストを実行する
uv run ruff check .   # コードの間違いを探す
uv run ruff format .  # コードの見た目を整える
```

## ライセンス

[MIT](LICENSE)
