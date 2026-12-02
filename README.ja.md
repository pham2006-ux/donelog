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

## 普通の言葉で質問する（AI検索）

```powershell
tasklog ask "ログイン機能って終わった？"
```

```text
Answer: Done
ログイン画面は T-0003 で作られ、T-0007 でテストも追加されています。

Evidence:
  T-0003  done         ログイン画面を作った                      2026-12-02 14:36
  T-0007  done         ログインのテストを追加                    2026-12-02 15:10
```

答えは **Done（完了）**・**In progress（作業中）**・**Not started（未着手）**・**Not recorded（記録なし）** のどれかで、根拠にしたタスクのIDがつきます。
表示するIDは、タスクログに実在するものだけです。AIがそれ以外のIDを返しても、表示する前に取り除きます。
タスクが多いときは、キーワードと新しさで関係の深い100件に絞ってから、AIに渡します。

### Claude Code の中で質問する（追加の費用なし）

Claude Code を使っている最中なら、そのまま「ログイン機能って終わった？」と聞いてください。
Claude Code が `search_tasks` の道具を使って答えるので、追加でAIを呼び出しません。

### AIの呼び出し先（バックエンド）を選ぶ

`tasklog ask` は `.tasklog/config.json` の設定を使います。

```json
{"ask_backend": "claude-code", "model": null}
```

| `ask_backend` | 動き方 | 費用 |
| --- | --- | --- |
| `claude-code`（初期値） | インストール済みの Claude Code を非対話モード（`claude -p`）で呼び出す | Claude の Pro/Max プランの範囲内 |
| `anthropic-api` | Anthropic API を呼び出す | 使った分だけの従量課金 |

質問ごとに選ぶこともできます：`tasklog ask --backend anthropic-api "..."`
`model` は省略できます。`null` のときは、Claude Code の初期のモデル、API では `claude-opus-5-5` を使います。

**claude-code：** tasklog は、呼び出す Claude Code の環境変数から `ANTHROPIC_API_KEY` を外します。そのため質問は必ずプランの範囲で答えられ、APIキーに課金されることはありません。

**anthropic-api：** 追加のパッケージを入れ、`TASKLOG_ANTHROPIC_API_KEY` という名前の環境変数にAPIキーを入れてください。`ANTHROPIC_API_KEY` ではない理由は、それが設定されていると Claude Code 自体がプランではなくAPIの従量課金で動いてしまうためです（[サポート記事](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-or-max-plan)）。

```powershell
uv tool install --reinstall ".[api]"
$env:TASKLOG_ANTHROPIC_API_KEY = "sk-ant-..."   # このターミナルの中だけ有効
```

tasklog は `.env` ファイルを作ることも、読むこともありません。

## コマンド一覧

| コマンド | 内容 |
| --- | --- |
| `tasklog init` | `.tasklog/` を作り、`.gitignore` に追加し、`CLAUDE.md` に指示を追記し（先に確認します）、MCP の登録方法を表示する |
| `tasklog add "タイトル"` | 手でタスクを追加する（`-m` 要約、`--status` 状態、`-f` ファイル、`-t` タグ） |
| `tasklog list [--status S]` | 新しい順に一覧を出す |
| `tasklog search 語 [--status S]` | タイトル・要約・ファイル名・タグから探す。すべての語を含むものが出る |
| `tasklog show ID` | 1件の詳細を出す |
| `tasklog done ID` | 完了にする |
| `tasklog ask "質問" [--backend B]` | AI検索。タスクログをもとに答える |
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

- タスクは、プロジェクトの中の `.tasklog/tasklog.db`（SQLite）に保存します。利用状況の送信（テレメトリ）はしません。
- `tasklog ask` 以外の機能は、インターネットなしで動き、何も送信しません。
- **`tasklog ask` は、質問と最大100件のタスク（タイトル・要約・ファイル名・タグ）を Claude に送ります。** 送り先は、バックエンドの設定により Claude Code または Anthropic API です。
- `tasklog init` は `.tasklog/` を `.gitignore` に追加します。チームと共有したいときは、書き出したファイルをコミットしてください：`tasklog export --format md -o TASKLOG.md`

## 開発

```powershell
uv sync --all-extras  # 必要なライブラリを入れる（追加の anthropic パッケージも含む）
uv run pytest         # テストを実行する
uv run ruff check .   # コードの間違いを探す
uv run ruff format .  # コードの見た目を整える
```

## 貢献

バグ報告や提案を歓迎します。やり方は [CONTRIBUTING.md](CONTRIBUTING.md) を見てください（日本語で書いて大丈夫です）。変更履歴は [CHANGELOG.md](CHANGELOG.md) にあります。

## ライセンス

[MIT](LICENSE)
