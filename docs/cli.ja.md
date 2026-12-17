# donelog CLI ガイド

[English](cli.md) ・ [VS Code 拡張機能ガイド](vscode.ja.md)

この文書は、donelog を**ターミナル**で使う方法をまとめたものです。
ターミナルとは、文字でコマンドを打って PC を動かす画面です。
Windows なら PowerShell、または VS Code の下側に出る「ターミナル」を使います。

## 完成形

先に、使い終わったときの画面を見てください。
`donelog list` と打つと、AI がした作業がタスクとして並びます。

```text
T-0003  done         READMEを書く                              2026-12-03 10:00
T-0002  in_progress  テストを書く                              2026-12-03 09:40
T-0001  todo         ログイン画面を作る                        2026-12-03 09:15

3 tasks: 1 in_progress, 1 todo, 1 done
```

- 左から、タスクID・状態・タイトル・更新日時です。
- 最後の行は、状態ごとの件数です。
- 本物のターミナルでは、状態に色がつきます（作業中は青、未着手は黄、完了は緑）。

## 目次

1. [CLI 版と GUI 版の違い](#1-cli-版と-gui-版の違い)
2. [ことば](#2-ことば)
3. [インストール](#3-インストール)
4. [プロジェクトで始める](#4-プロジェクトで始める)
5. [タスクを見る・探す](#5-タスクを見る探す)
6. [タスクを追加・編集・削除する](#6-タスクを追加編集削除する)
7. [AI に質問する](#7-ai-に質問する)
8. [書き出す](#8-書き出す)
9. [セットアップを確認する](#9-セットアップを確認する)
10. [困ったとき](#10-困ったとき)
11. [コマンド早見表](#11-コマンド早見表)

## 1. CLI 版と GUI 版の違い

donelog には、使い方が2つあります。

| | CLI 版（この文書） | GUI 版（VS Code 拡張機能） |
| --- | --- | --- |
| 使う場所 | ターミナル | VS Code の左側のサイドバー |
| 操作 | コマンドを打つ | ボタンを押す |
| 向いている場面 | 慣れた人が速く操作したいとき。スクリプトから使うとき | 一覧を眺めたいとき。コマンドを覚えたくないとき |
| 必要なもの | `donelog` コマンド | `donelog` コマンド ＋ 拡張機能 |

どちらも、同じ記録（`.donelog/donelog.db`）を読み書きします。
CLI でタスクを追加すると、数秒で VS Code の一覧にも出ます。

GUI 版は、裏で CLI 版を動かしています。
だから GUI 版を使うときも、先に CLI 版のインストールが必要です。

## 2. ことば

この文書に出てくることばです。

| ことば | 意味 |
| --- | --- |
| コマンド | ターミナルに打つ命令。例：`donelog list` |
| オプション | コマンドの後ろにつける設定。`--` か `-` で始まる。例：`--status done` |
| タスク | 1つの作業のまとまり。タイトル・状態・要約などを持つ |
| タスクID | タスクの番号。`T-0001` の形。コマンドでは `1` だけでも通じる |
| 状態 | `todo`（未着手）・`in_progress`（作業中）・`done`（完了）の3つ |
| Claude Code | AI が会話しながらコードを書く道具。donelog に作業を記録する役 |
| MCP | AI が外部の道具を呼び出すための共通の決まり。Claude Code はこれで donelog を呼ぶ |
| CLAUDE.md | Claude Code が作業の前に読む指示書。プロジェクトのフォルダに置く |

## 3. インストール

### 必要なもの

- **uv**（おすすめ）：Python のプログラムを入れる道具です。[入れ方](https://docs.astral.sh/uv/getting-started/installation/)
- **Python 3.11 以上**：uv が自動で用意します。

### 手順

donelog は [PyPI](https://pypi.org/project/donelog/)（Python のプログラムの公開場所）に出しています。ターミナルで次を実行してください。

```powershell
uv tool install donelog
```

uv を使わない場合は、Python 3.11 以上が入っていれば pip でも入れられます。

```powershell
pip install donelog
```

uv で入れると donelog 専用の環境に入るので、PC のほかの Python のパッケージとぶつかりません。

### 確認

**新しい**ターミナルを開いて、次を打ちます。

```powershell
donelog --version
```

次のように出れば成功です。

```text
donelog 0.2.0
```

> **`donelog` が見つからないと出たとき**
> uv で入れた場合は、`uv tool update-shell` を実行して、ターミナルを開き直してください。
> uv が入れたプログラムの場所が、PC に登録されます。
> pip で入れた場合は、Python の `Scripts` フォルダを PATH に足すか、`donelog` の代わりに `python -m donelog` と打ってください。

## 4. プロジェクトで始める

記録したいプロジェクトのフォルダで、1回だけ次を実行します。

```powershell
donelog init --connect-claude
```

このコマンドは、次の4つをします。

1. `.donelog/` フォルダを作る（記録はここに入る）
2. `.gitignore` に `.donelog/` を足す（記録を Git に入れないため）
3. `CLAUDE.md` に、作業を記録する指示を足す（先に確認します。今の内容は消えません）
4. Claude Code に donelog を登録する（`--connect-claude` を付けたとき）

最後に Claude Code を再起動します。
これで、Claude Code の作業が自動で記録されるようになります。

### 確認

次を打って、全部に `✓` がつけば準備完了です。

```powershell
donelog doctor
```

くわしくは [9. セットアップを確認する](#9-セットアップを確認する) を見てください。

> **Windows を使う人へ**
> Claude Code は、`C:\作業` と `c:\作業` を別のフォルダとして扱います。
> ターミナルは大文字の `C:`、VS Code は小文字の `c:` を使います。
> `donelog init --connect-claude` は、両方の書き方で登録します。

## 5. タスクを見る・探す

### 一覧を見る：`donelog list`

```powershell
donelog list
```

新しい順に、最大50件が出ます。

よく使うオプションです。

| オプション | すること | 例 |
| --- | --- | --- |
| `--status`（`-s`） | 1つの状態だけ出す | `donelog list -s in_progress` |
| `--limit`（`-n`） | 出す件数を変える。`0` で全部 | `donelog list -n 0` |

### キーワードで探す：`donelog search`

```powershell
donelog search ログイン
```

```text
T-0004  in_progress  ログイン画面を作る                        2026-12-03 10:26
T-0001  todo         ログイン画面を作る                        2026-12-03 02:59
```

- タイトル・要約・ファイル名・タグから探します。
- 「認証」のような2文字の日本語でも見つかります。
- 語を2つ以上並べると、**全部を含む**タスクだけが出ます。例：`donelog search ログイン テスト`

### 1件の詳細を見る：`donelog show`

```powershell
donelog show 4
```

```text
T-0004  ログイン画面を作る

Status:     todo
Source:     human
Created:    2026-12-03 10:26
Updated:    2026-12-03 10:26
Completed:  -
Verified:   -
Files:      src/login.tsx
Tags:       auth

Summary:
- フォームを追加
```

- `Source` は、記録したのが人（`human`）か AI（`ai`）かです。
- `Verified` は、AI が「本当に終わっている」と確かめた日時です。
- AI の確認で直しが必要だったときは、最後に `Check note`（確認メモ）が出ます。

## 6. タスクを追加・編集・削除する

### 手で追加する：`donelog add`

```powershell
donelog add "ログイン画面を作る" -m "- フォームを追加" -f src/login.tsx -t auth
```

```text
Added T-0004: ログイン画面を作る
```

| オプション | すること |
| --- | --- |
| `-m` | 要約。何をしたかを書く |
| `--status` | 最初の状態。書かなければ `todo` |
| `-f` | 変えたファイル。何回でも書ける |
| `-t` | タグ。何回でも書ける |

タイトルは60文字までです。

### 完了にする：`donelog done`

```powershell
donelog done 4
```

```text
Marked T-0004 as done: ログイン画面を作る
```

### 状態を変える：`donelog status`

完了から作業中に戻すときなどに使います。

```powershell
donelog status 4 in_progress
```

```text
Changed T-0004 to in_progress: ログイン画面を作る
```

状態に書けるのは `todo`・`in_progress`・`done` だけです。
ほかの語を書くと、使える語の一覧つきでエラーになります。

ID を並べると、まとめて変えられます。状態は最後に書きます。

```powershell
donelog status 2 3 done
```

```text
Changed T-0002 to done: テストを書く
Changed T-0003 to done: READMEを書く
```

1つでも ID が見つからないときは、どのタスクも変わりません。

### 中身を書き直す：`donelog edit`

登録済みのタスクの、タイトル・要約・状態・ファイル・タグを書き直します。

```powershell
donelog edit 4 --title "ログイン画面を作る（PC 版）" -m "- フォームを追加"
```

```text
Edited T-0004: ログイン画面を作る（PC 版）
```

| オプション | すること |
| --- | --- |
| `--title` | タイトルを書き直す（60文字まで） |
| `-m` | 要約を書き直す。`-m ""` で空にする |
| `--status` | 状態を変える |
| `-f` | ファイルを、書いたものに入れかえる。何回でも書ける |
| `--no-files` | ファイルを全部消す |
| `-t` | タグを、書いたものに入れかえる。何回でも書ける |
| `--no-tags` | タグを全部消す |

- 書かなかった項目は、今のまま残ります。
- 何も変わらないときは `T-0004 is unchanged.` と出ます。
- AI の確認済みの印は、要約・状態・ファイルを変えると外れます。

### 削除する：`donelog delete`

タスクを記録から消します。**元に戻せません。**

```powershell
donelog delete 2 3
```

```text
  T-0002  テストを書く
  T-0003  READMEを書く
Delete 2 tasks? This cannot be undone. [y/N]:
```

`y` を打って Enter を押すと消えます。
そのまま Enter を押すと、何も消さずに終わります。

- 確認なしで消すときは `--yes`（`-y`）を付けます。
- 1つでも ID が見つからないときは、どのタスクも消えません。
- 消した ID は、ほかのタスクに使い回されません。
- AI（Claude Code）には削除の機能がありません。消せるのは人だけです。

## 7. AI に質問する

普通の言葉で質問すると、記録をもとに AI が答えます。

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

- 答えは `Done`・`In progress`・`Not started`・`Not recorded`（記録なし）のどれかです。
- `Evidence` は、答えの根拠にしたタスクです。記録にある ID だけが出ます。
- 答えが出るまで、**ふつう10〜30秒**かかります。止まって見えても待ってください。
- 質問と、関係するタスク最大100件が Claude に送られます。

AI の呼び出し先は、`.donelog/config.json` で選べます。

| 設定 | 動き方 | 費用 |
| --- | --- | --- |
| `claude-code`（初期値） | 入っている Claude Code を使う | Claude の Pro/Max プランの範囲内 |
| `anthropic-api` | Anthropic API（Claude）を使う | 使った分だけ払う |
| `openai-api` | OpenAI API を使う | 使った分だけ払う |
| `gemini-api` | Gemini API（Google）を使う | 使った分だけ払う |

API を使うときは、環境変数に API キーを入れます。
`anthropic-api` は `DONELOG_ANTHROPIC_API_KEY` です。
`openai-api` は `DONELOG_OPENAI_API_KEY` です。
`gemini-api` は `DONELOG_GEMINI_API_KEY` です。
環境変数とは、PC やターミナルが覚えておく設定値です。
くわしくは [README](../README.ja.md#aiの呼び出し先バックエンドを選ぶ) を見てください。

## 8. 書き出す

全タスクを1つのファイルにまとめます。チームに共有するときに使います。

```powershell
donelog export -o DONELOG.md
```

```text
Exported to DONELOG.md
```

- `-f json` を付けると、JSON（プログラムが読みやすい形式）で書き出します。
- `-o` を付けないと、画面に出します。

## 9. セットアップを確認する

「Claude Code が作業しても記録されない」ときは、まずこれを打ちます。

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

- `✓` は問題なし、`!` は注意、`✗` は直す必要がある項目です。
- 問題がある項目の下に、`→` で直し方が出ます。
- Claude Code に問い合わせるので、数秒かかります。
- `✗` が1つでもあると、終了コード（プログラムの結果を表す数字）が `1` になります。スクリプトで使うときの目印です。

| 項目 | 調べること | `✗` や `!` のときの直し方 |
| --- | --- | --- |
| Project | このフォルダで donelog を始めたか | `donelog init` を実行する |
| Task database | 記録のファイルを読めるか | 表示された手順に従う |
| AI search | `.donelog/config.json` の書き方 | ファイルを直すか、消して `donelog init` |
| AI の API | API を使う設定のときだけ。キーとライブラリ | 表示されたコマンドを実行する |
| CLAUDE.md | 記録の指示が書いてあるか | `donelog init` を実行して「はい」を選ぶ |
| Claude Code | `claude` コマンドがあるか | Claude Code を入れる |
| Connection | Claude Code に donelog が登録されているか | `donelog init --connect-claude` を実行する |

## 10. 困ったとき

### `donelog` が見つからない

uv で入れた場合は、`uv tool update-shell` を実行して、ターミナルを開き直します。
それでも出ないときは、`uv tool list` に `donelog` があるか確かめてください。
pip で入れた場合は、Python の `Scripts` フォルダを PATH に足すか、`python -m donelog` を使ってください。

### `donelog is not set up in ...` と出る

そのフォルダでは、まだ始めていません。
プロジェクトのフォルダに移動してから、`donelog init` を実行します。
フォルダの移動は `cd フォルダの場所` です。

### Claude Code が作業しても記録されない

1. `donelog doctor` を実行して、`✗` の項目を直します。
2. Claude Code を再起動します。
3. Claude Code に `claude mcp list` を打ってもらい、`donelog ... ✓ Connected` と出るか確かめます。

Windows では、VS Code から始めた Claude Code だけ記録されないことがあります。
大文字の `C:` と小文字の `c:` の違いが原因です。
`donelog init --connect-claude` をもう一度実行すると直ります。

### `donelog ask` が終わらない

答えには、ふつう10〜30秒かかります。
2分たってもエラーが出ないときは、`Ctrl + C` で止めて、もう一度試してください。
止まったままなら、`claude -p "hello"` を打って Claude Code 自体が動くか確かめます。

### 色をつけたくない

環境変数 `NO_COLOR` を設定すると、色がなくなります。

```powershell
$env:NO_COLOR = "1"
```

ファイルや別のプログラムに出力を渡すときは、自動で色がなくなります。

## 11. コマンド早見表

| コマンド | すること |
| --- | --- |
| `donelog init [--connect-claude] [-y]` | このフォルダで始める。`-y` は CLAUDE.md への追記を確認なしで行う |
| `donelog add "タイトル" [-m 要約] [--status 状態] [-f ファイル] [-t タグ]` | 手でタスクを追加する |
| `donelog list [-s 状態] [-n 件数]` | 新しい順に一覧を出す |
| `donelog search 語... [-s 状態] [-n 件数]` | キーワードで探す |
| `donelog show ID` | 1件の詳細を出す |
| `donelog done ID` | 完了にする |
| `donelog status ID... 状態` | 状態を変える。ID は何個でも書ける |
| `donelog edit ID [--title タイトル] [-m 要約] [--status 状態] [-f ファイル] [-t タグ]` | 中身を書き直す |
| `donelog delete ID... [-y]` | 削除する（確認あり。元に戻せない） |
| `donelog ask "質問" [-b claude-code\|anthropic-api\|openai-api\|gemini-api]` | AI に質問する |
| `donelog export [-f md\|json] [-o ファイル]` | 全タスクを書き出す |
| `donelog doctor` | セットアップを確認する |
| `donelog mcp` | MCP サーバーを起動する（Claude Code が使う。手で打つことはない） |
| `donelog --version` | バージョンを出す |
| `donelog コマンド --help` | そのコマンドの説明を出す |

### プログラムから使う（`--json`）

ほとんどのコマンドは `--json` を付けると、結果を JSON 1行で出します。
VS Code 拡張機能は、この出力を読んでいます。
形式は [README](../README.ja.md#プログラムやエディタ向けの-json-出力) にあります。
