# donelog

[English README](README.md)

<!-- 動作の様子のGIFをここに置く: ![demo](docs/demo.gif) -->

- donelog は、AIコーディングエージェント（Claude Code）がした作業を、MCP を通して自動で「タスク」として記録します。
- 記録したタスクは、あとからキーワードや状態で探せます。「認証」のような2文字の日本語でも見つかります。
- 「ログイン機能って終わった？」のように普通の言葉で質問すると、実在するタスクのIDを根拠にして答えます。

## ガイド

| ガイド | 内容 |
| --- | --- |
| [CLI ガイド](docs/cli.ja.md)（[English](docs/cli.md)） | ターミナルで donelog を使う手順 |
| [VS Code 拡張機能ガイド](docs/vscode.ja.md)（[English](docs/vscode.md)） | VS Code・Cursor のサイドバーで donelog を使う手順 |

## インストール

Python 3.11 以上が必要です。donelog は [PyPI](https://pypi.org/project/donelog/) に公開しています。

おすすめは [uv](https://docs.astral.sh/uv/getting-started/installation/) で入れる方法です。donelog 専用の環境に入るので、PC のほかの Python のパッケージとぶつかりません。

```powershell
uv tool install donelog
```

uv がなければ、pip でも入れられます。

```powershell
pip install donelog
```

新しいターミナルを開いて、動くか確かめます。

```powershell
donelog --version
```

`donelog` が見つからないと出たとき：

- **uv で入れた場合：** `uv tool update-shell` を実行してから、ターミナルを開き直してください。
- **pip で入れた場合：** pip がコマンドを置くフォルダ（Windows では Python の `Scripts` フォルダ）が PATH に入っていません。PATH に足すか、`donelog` の代わりに `python -m donelog` と打ってください。

あとで新しい版にするときは、`uv tool upgrade donelog` か `pip install --upgrade donelog` です。

## はじめかた

記録したいプロジェクトのフォルダで、次を実行します。

```powershell
donelog init                      # .donelog/ を作り、CLAUDE.md に指示を追記する
donelog add "READMEを書く"        # 手でタスクを追加する
donelog list                      # 新しい順に一覧を出す
donelog search 認証               # キーワードで探す
donelog done T-0001               # 完了にする
donelog status T-0001 todo        # 状態を変える(todo / in_progress / done)
donelog edit T-0001 --title "README を書く(英語)"   # 中身を書き直す
donelog delete T-0001             # 削除する(確認あり。元に戻せない)
```

## Claude Code に登録する

いちばん簡単なのは、donelog に登録させる方法です。**記録したいプロジェクトのフォルダで** 次を実行してください。

```powershell
donelog init --connect-claude
```

donelog が代わりに `claude mcp add` を実行します。自分で登録したいときは、`donelog init` の最後に表示されるコマンドを使ってください。お使いのPCに合わせたコマンドが出ます。例：

```powershell
claude mcp add --scope local donelog -- C:\Users\you\.local\bin\donelog.exe mcp
```

登録はそのプロジェクトだけに効きます（`local` スコープ）。
そのあと Claude Code を再起動して、つながったか確かめます。

```powershell
claude mcp list
```

`donelog: ... ✓ Connected` と出れば成功です。これ以降、Claude Code は `CLAUDE.md` の指示に従って、`add_task` と `update_task` で作業を記録します。

うまくいかないときは `donelog doctor` を実行してください。設定を全部確かめて、問題ごとに直し方を表示します。

### Windows での注意

- PowerShell か VS Code のターミナルを使い、コマンドは1つずつ実行してください。
- `uv tool install` ではなく、クローンしたフォルダで `uv run` を使っている場合は、`donelog init` が Python のフルパス入りのコマンドを表示します。例：

  ```powershell
  claude mcp add --scope local donelog -- "C:\path\to\donelog\.venv\Scripts\python.exe" -m donelog mcp
  ```

- Claude Code は、`C:\work` と `c:\work` を別のフォルダとして扱います。ターミナルは大文字の `C:`、VS Code は小文字の `c:` を使います。`donelog init --connect-claude` は両方に登録するので、どちらから Claude Code を起動しても donelog が見つかります。
- 登録を消すとき：`claude mcp remove donelog`

## VS Code 拡張機能

[vscode-extension/](vscode-extension/) フォルダに、VS Code の拡張機能があります。サイドバーにタスクを表示し、Claude Code の作業中も自動で更新されます。検索・AIへの質問・追加・完了・書き出しもできます。上の `donelog` コマンドを使って動くので、先にそちらをインストールしてください。
[Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=pham2006-ux.donelog) から入れるか、VS Code の拡張機能の画面で「donelog」と検索してください。ターミナルからも入れられます。

```powershell
code --install-extension pham2006-ux.donelog
```

リポジトリから作って入れる方法（Cursor など）は、下の「開発」にあります。

手順は [VS Code 拡張機能ガイド](docs/vscode.ja.md) に、要点は [vscode-extension/README.md](vscode-extension/README.md) にまとめています。

## 普通の言葉で質問する（AI検索）

```powershell
donelog ask "ログイン機能って終わった？"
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

`donelog ask` は `.donelog/config.json` の設定を使います。

```json
{"ask_backend": "claude-code", "model": null}
```

| `ask_backend` | 動き方 | 費用 |
| --- | --- | --- |
| `claude-code`（初期値） | インストール済みの Claude Code を非対話モード（`claude -p`）で呼び出す | Claude の Pro/Max プランの範囲内 |
| `anthropic-api` | Anthropic API（Claude）を呼び出す | 使った分だけの従量課金 |
| `openai-api` | OpenAI API を呼び出す | 使った分だけの従量課金 |
| `gemini-api` | Gemini API（Google）を呼び出す | 使った分だけの従量課金 |

質問ごとに選ぶこともできます：`donelog ask --backend openai-api "..."`
`model` は省略できます。`null` のときは、下の表の初期モデルを使います。
別のモデルを使うときは、名前を書きます。
例：`{"ask_backend": "openai-api", "model": "gpt-6.2-astra"}`

| `ask_backend` | APIキーを入れる環境変数 | 初期モデル |
| --- | --- | --- |
| `claude-code` | なし | Claude Code の初期モデル |
| `anthropic-api` | `DONELOG_ANTHROPIC_API_KEY` | `claude-opus-5-5` |
| `openai-api` | `DONELOG_OPENAI_API_KEY` | `gpt-6.2-sol` |
| `gemini-api` | `DONELOG_GEMINI_API_KEY` | `gemini-3.8-flash` |

**claude-code：** donelog は、呼び出す Claude Code の環境変数から `ANTHROPIC_API_KEY` を外します。そのため質問は必ずプランの範囲で答えられ、APIキーに課金されることはありません。

**APIを使うとき：** 3つのAPIのライブラリは donelog に入っています。
追加で入れるものはありません。
上の表の環境変数に、APIキーを入れてください。

```powershell
$env:DONELOG_OPENAI_API_KEY = "sk-..."   # このターミナルの中だけ有効
```

donelog が読むのは `DONELOG_` で始まる名前だけです。
`ANTHROPIC_API_KEY`・`OPENAI_API_KEY`・`GEMINI_API_KEY` は読みません。
そのため、別のツール用のキーで課金されることはありません。
特に Claude では大事です。
`ANTHROPIC_API_KEY` があると、Claude Code 自体が従量課金で動くためです（[サポート記事](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-or-max-plan)）。

donelog は `.env` ファイルを作ることも、読むこともありません。

## コマンド一覧

| コマンド | 内容 |
| --- | --- |
| `donelog init [--connect-claude]` | `.donelog/` を作り、`.gitignore` に追加し、`CLAUDE.md` に指示を追記する（先に確認します）。`--connect-claude` を付けると Claude Code への登録まで行い、付けないと登録方法を表示する |
| `donelog add "タイトル"` | 手でタスクを追加する（`-m` 要約、`--status` 状態、`-f` ファイル、`-t` タグ） |
| `donelog list [--status S]` | 新しい順に一覧を出す |
| `donelog search 語 [--status S]` | タイトル・要約・ファイル名・タグから探す。すべての語を含むものが出る |
| `donelog show ID` | 1件の詳細を出す |
| `donelog done ID` | 完了にする |
| `donelog status ID... 状態` | 状態を `todo`(未着手)・`in_progress`(作業中)・`done`(完了)に変える。完了から戻すこともできる。ID は何個でも書ける(全部変わるか、何も変わらないかのどちらか) |
| `donelog edit ID` | タイトル(`--title`)・要約(`-m`)・状態・ファイル(`-f`、`--no-files`)・タグ(`-t`、`--no-tags`)を書き直す。書かなかった項目は今のまま |
| `donelog delete ID... [--yes]` | タスクを削除する。`--yes` がなければ確認する。元に戻せない。消した ID は使い回さない |
| `donelog ask "質問" [--backend B]` | AI検索。タスクログをもとに答える |
| `donelog export [--format md\|json] [-o ファイル]` | 全タスクを書き出す |
| `donelog doctor` | 設定（プロジェクト・記録・AIの設定・CLAUDE.md・Claude Code との接続）を確かめ、問題の直し方を出す |
| `donelog mcp` | MCP サーバーを起動する（Claude Code が使う） |

状態は `todo`（未着手）・`in_progress`（作業中）・`done`（完了）のどれかです。絞り込みでは `all`（すべて）も使えます。IDは `T-0001` の形ですが、`1` だけでも通じます。

### プログラムやエディタ向けの JSON 出力

`init`・`add`・`list`・`search`・`show`・`done`・`status`・`edit`・`delete`・`ask`・`doctor`・`export -o ファイル` に `--json` を付けると、結果を JSON 1行で出します。VS Code 拡張はこの出力を読んでいます。

```json
{"ok": true, "data": {"count": 1, "truncated": false, "tasks": [{"display_id": "T-0001", "title": "...", "status": "done"}]}}
{"ok": false, "error": {"code": "not_initialized", "message": "..."}}
```

エラーの種類は `not_initialized`（未初期化）・`not_found`（見つからない）・`invalid`（入力が不正）・`config`（設定ファイルの誤り）・`ask_failed`（AI検索の失敗）・`database`（データベースの誤り）・`io`（ファイルの読み書きの失敗）・`conflict`（元に戻す前にタスクが変わっていた）です。`ok` が false のとき、終了コードは 1 になります。`--json` を付けた `init` は質問をしません。`CLAUDE.md` に追記するときは `--yes` も付けてください。同じ理由で、`delete --json` には `--yes` が必要です。`status` は ID ごとの `{task, changed, before}` を `results` に入れて返します(1件目は `task`・`changed` にも入ります)。`before` は変える前のタスクで、VS Code 拡張機能の「元に戻す」が使います。`edit` は `{task, changed, before}`、`delete` は消したタスクの一覧 `deleted` を返します。

## MCP の道具

| 道具 | 内容 |
| --- | --- |
| `add_task` | タスクを追加する（タイトル・要約・状態・ファイル・タグ）。同じタイトルの未着手・作業中タスクがあれば、新しく作らずにそれを先へ進める（前には戻さない。元の要約も残す） |
| `update_task` | 状態や要約を更新する |
| `search_tasks` | キーワードと状態で探す |
| `list_tasks` | 新しい順に一覧を返す |
| `get_task` | 1件の詳細を返す |
| `add_todo_tasks` | 未着手のタスクをまとめて登録する（要件定義書から作るときなど）。同じタイトルがあれば飛ばす |
| `list_unverified_tasks` | まだAIが確かめていない完了タスクを返す |
| `verify_task` | 完了タスクが本当に終わっているかを記録する。終わっていなければ、メモを付けて作業中に戻す |

### タスク一覧づくりと、完了の確認

- **要件定義書からタスクを作る。** Claude Code に要件定義書を渡して「タスクにして」と頼みます。先に一覧を見せてくれるので、OK すると全部が「未着手」で登録されます。
- **完了タスクを確かめる。** Claude Code は、その回で最初にファイルを変える前に、まだ誰も確かめていない完了タスクを確認します。本当に終わっていれば「確認済み」になります。終わっていなければ、メモを付けて「作業中」に戻し、直す前にあなたの許可を求めます。

## データとプライバシー

- タスクは、プロジェクトの中の `.donelog/donelog.db`（SQLite）に保存します。利用状況の送信（テレメトリ）はしません。
- `donelog ask` 以外の機能は、インターネットなしで動き、何も送信しません。
- **`donelog ask` は、質問と最大100件のタスク（タイトル・要約・ファイル名・タグ）を Claude に送ります。** 送り先は、選んだAIです（Claude Code・Anthropic API・OpenAI・Google Gemini）。
OpenAI には、質問を保存しないよう指定しています（`store: false`）。
各社のデータの扱いは、各社の規約に従います。
- `donelog init` は `.donelog/` を `.gitignore` に追加します。チームと共有したいときは、書き出したファイルをコミットしてください：`donelog export --format md -o DONELOG.md`

## 開発

```powershell
uv sync --all-extras  # 必要なライブラリを入れる
uv run pytest         # テストを実行する
uv run ruff check .   # コードの間違いを探す
uv run ruff format .  # コードの見た目を整える
```

PyPI ではなく、クローンしたリポジトリから CLI を入れるときは、リポジトリのフォルダで `uv tool install .` を実行します。

VS Code 拡張機能をリポジトリから作って入れるとき（Node.js 20 以上が必要です）：

```powershell
cd vscode-extension
npm ci
npx vsce package --no-dependencies
code --install-extension donelog-0.1.0.vsix   # 数字は vscode-extension/package.json の version
```

Cursor に入れるときは、`code --install-extension` を `cursor --install-extension` に変えます。

## donelog を気に入ってくれたら

> 今まで歩いてきた足あとは、君を裏切らない。
> *The footprints you have left so far will never betray you.*

donelog は、AI がした作業の足あとを残すツールです。
もし役に立ったら、広めてもらえるとうれしいです。

- GitHub で ⭐（スター）を付ける
- 友だちやチームに教える
- SNS やブログで紹介する

ひとつの紹介が、次の誰かに届きます。ありがとうございます！

## 貢献

バグ報告や提案を歓迎します。やり方は [CONTRIBUTING.md](CONTRIBUTING.md) を見てください（日本語で書いて大丈夫です）。変更履歴は [CHANGELOG.md](CHANGELOG.md) にあります。

## ライセンス

[MIT](LICENSE)
