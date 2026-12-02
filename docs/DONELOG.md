# Task log

20 tasks

## T-0001 MCPサーバーと5つの道具を作った

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:42 UTC
- Updated: 2026-12-02 05:42 UTC
- Completed: 2026-12-02 05:42 UTC
- Files: `src/tasklog/mcp_server.py`, `src/tasklog/cli.py`, `tests/test_mcp_server.py`
- Tags: phase2, mcp

- tasklog mcp コマンドを追加した
- add_task / update_task / search_tasks / list_tasks / get_task を実装した
- 呼び出し元の名前(claude-code)を agent に自動で入れるようにした
- MCPクライアント経由のテストを追加した

## T-0002 tasklog init を作った(CLAUDE.md追記・.gitignore)

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:42 UTC
- Updated: 2026-12-02 05:42 UTC
- Completed: 2026-12-02 05:42 UTC
- Files: `src/tasklog/project.py`, `src/tasklog/cli.py`, `tests/test_init.py`
- Tags: phase2, init

- .tasklog/ とデータベースを作るようにした
- .gitignore に .tasklog/ を追記するようにした
- CLAUDE.md に記録の指示を追記する前に確認を出すようにした
- MCP の登録コマンドを表示するようにした

## T-0003 Claude Code に登録して自動記録を確認した

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:42 UTC
- Updated: 2026-12-02 05:42 UTC
- Completed: 2026-12-02 05:42 UTC
- Files: `src/tasklog/mcp_server.py`
- Tags: phase2, e2e

- 一時フォルダで claude -p に作業を頼み、タスクが自動で記録されることを確認した
- 要約の改行が文字の \n で届く問題を見つけて直した
- このリポジトリでも tasklog init と claude mcp add を実行した

## T-0004 READMEにClaude Codeへの登録手順を書いた

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:42 UTC
- Updated: 2026-12-02 05:42 UTC
- Completed: 2026-12-02 05:42 UTC
- Files: `README.md`, `README.ja.md`
- Tags: phase2, docs

- 英語版と日本語版の README を書き直した
- Windows 向けの登録手順と注意点を書いた
- コマンド一覧と MCP の道具一覧を書いた

## T-0005 AI検索 tasklog ask とバックエンド切り替えを作る

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:43 UTC
- Updated: 2026-12-02 05:54 UTC
- Completed: 2026-12-02 05:54 UTC
- Tags: phase3, ask

- 質問から語を取り出し、キーワードと新しさで最大100件に絞るようにした
- claude-code(claude -p)と anthropic-api の2つのバックエンドを作った
- 実在しないIDを取り除き、根拠がなければ「記録なし」にするようにした
- 本物の Claude Code で、APIキーなしで7秒前後で答えが返ることを確認した

## T-0006 claude-code バックエンドをプラン内で安全に動かす

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:54 UTC
- Updated: 2026-12-02 05:54 UTC
- Completed: 2026-12-02 05:54 UTC
- Files: `src/tasklog/backends.py`, `tests/test_backends.py`
- Tags: phase3, security, windows

- 子プロセスから ANTHROPIC_API_KEY と ANTHROPIC_AUTH_TOKEN を外した
- 質問とタスクは標準入力で渡し、Windows の claude.cmd で引数が壊れないようにした
- フック・MCP・道具を切って、速く安く動くようにした

## T-0007 AI検索の回答を質問と同じ言語・普通の口調にした

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:54 UTC
- Updated: 2026-12-02 05:54 UTC
- Completed: 2026-12-02 05:54 UTC
- Files: `src/tasklog/ask.py`
- Tags: phase3, prompt

- ユーザーの CLAUDE.md の口調が回答に混ざる問題を見つけた
- 言語と口調のルールを指示文に足した
- 英語の質問に英語で答えることを確認した

## T-0008 READMEにAI検索とバックエンドの説明を書いた

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:54 UTC
- Updated: 2026-12-02 05:54 UTC
- Completed: 2026-12-02 05:54 UTC
- Files: `README.md`, `README.ja.md`
- Tags: phase3, docs

- tasklog ask の使い方と出力例を書いた
- Claude Code の中で聞けば追加費用なしと書いた(F-24)
- AI検索ではタスクの内容がAIに送られることを書いた

## T-0009 公開準備(CI・CONTRIBUTING・CHANGELOG)

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 05:55 UTC
- Updated: 2026-12-02 06:04 UTC
- Completed: 2026-12-02 06:04 UTC
- Tags: phase4, release

- GitHub Actions で Windows/Ubuntu × Python 3.11/3.14 の4通りすべて合格した
- setup-uv のタグ指定ミス(v10 は存在しない)を v10.4.1 に直した
- CONTRIBUTING.md と CHANGELOG.md を作った
- コードレビューの指摘(HIGH 2件・MEDIUM 8件)を直した
- 要件定義書のフェーズ4にチェックを付けた

## T-0010 コードレビューの指摘を直した(安全性・入力チェック)

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 06:02 UTC
- Updated: 2026-12-02 06:02 UTC
- Completed: 2026-12-02 06:02 UTC
- Files: `src/tasklog/process.py`, `src/tasklog/backends.py`, `src/tasklog/ask.py`, `src/tasklog/store.py`, `src/tasklog/models.py`, `src/tasklog/config.py`, `tests/test_process.py`
- Tags: phase4, review, security

- claude を探すとき、今のフォルダを除くようにした(偽の claude.bat 対策)
- 大きすぎるIDや空の要約を、分かりやすいエラーにした
- 子プロセスから TASKLOG_ANTHROPIC_API_KEY なども外すようにした
- Windows のタイムアウトで子孫プロセスごと止めるようにした
- AIの説明文の架空のIDを消し、完了の根拠がなければ判定を下げるようにした

## T-0011 CI・CONTRIBUTING・CHANGELOGを作った

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 06:02 UTC
- Updated: 2026-12-02 06:02 UTC
- Completed: 2026-12-02 06:02 UTC
- Files: `.github/workflows/ci.yml`, `CONTRIBUTING.md`, `CHANGELOG.md`, `.gitattributes`
- Tags: phase4, ci, docs

- GitHub Actions で Windows/Ubuntu × Python 3.11/3.14 のテストと Ruff を回すようにした
- CONTRIBUTING.md にバグ報告と提案のしかたを書いた
- CHANGELOG.md に 0.1.0 の変更を書いた
- .gitattributes で改行コードを LF にそろえた

## T-0012 LICENSEとpyprojectの作者名をpham2006-uxにした

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 06:35 UTC
- Updated: 2026-12-02 06:35 UTC
- Completed: 2026-12-02 06:35 UTC
- Files: `LICENSE`, `pyproject.toml`
- Tags: release, privacy, license

- LICENSE の著作権者を pham2006-ux に変えた
- pyproject.toml の authors を pham2006-ux に変えた
- 本名を公開ファイルから外すため(本人の承認あり)
- ruff と pytest(172件)が通ることを確認した

## T-0013 正式名をdonelogにし、履歴のメアドと本名を書き換えた

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 07:04 UTC
- Updated: 2026-12-02 07:04 UTC
- Completed: 2026-12-02 07:04 UTC
- Files: `src/donelog/`, `pyproject.toml`, `LICENSE`, `README.md`, `README.ja.md`, `CHANGELOG.md`, `donelog 要件定義書 v0.1.md`
- Tags: rename, privacy, git

- 過去7件のコミットの作者を pham2006-ux の隠しメアドにした（git filter-repo、強制プッシュ）
- 古い LICENSE と pyproject.toml の本名も履歴から消した
- tasklog を donelog に改名した（パッケージ、コマンド、.donelog/、環境変数、MCP名）
- PyPI・VS Code Marketplace・Open VSX で donelog が空いていることを確認した
- Claude Code への登録を donelog でやり直し、接続を確認した

## T-0014 CLIに--jsonとinit --connect-claudeを足した

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 07:04 UTC
- Updated: 2026-12-02 07:04 UTC
- Completed: 2026-12-02 07:04 UTC
- Files: `src/donelog/cli.py`, `src/donelog/output.py`, `src/donelog/connect.py`, `src/donelog/process.py`, `tests/test_json_output.py`, `tests/test_connect.py`
- Tags: cli, json, vscode, mcp

- init/add/list/search/show/done/ask/export に --json を足した（ok・data・error の1行JSON）
- エラーに種類（not_initialized など）を付けた
- init --connect-claude で claude mcp add をプロジェクトのフォルダで実行するようにした
- 登録済みのときは already_registered と返す。本物の Claude Code で確認した
- テストを 172 件から 211 件に増やした

## T-0015 VS Code拡張を作った（サイドバー・検索・AIに聞く・追加・完了）

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 08:27 UTC
- Updated: 2026-12-02 08:27 UTC
- Completed: 2026-12-02 08:27 UTC
- Files: `vscode-extension/`, `.github/workflows/ci.yml`, `README.md`, `README.ja.md`, `CONTRIBUTING.md`
- Tags: vscode, extension, gui, typescript

- vscode-extension/ に TypeScript の拡張を作った（donelog CLI を --json で呼ぶ）
- サイドバーに状態ごとの一覧、詳細パネル、検索・AIに聞く・追加・完了・書き出し・初期化を付けた
- donelog.db だけを見張って自動更新する（-wal/-shm を見ると無限に読み直すバグを直した）
- 英語と日本語の表示、本物の VS Code と CLI を使うテスト 42 件を用意した
- .vsix を作って VS Code にインストールし、CI に拡張のジョブを足した

## T-0016 コードレビューの指摘を直した（uv の起動・PATH・AI検索の設定）

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 08:27 UTC
- Updated: 2026-12-02 08:27 UTC
- Completed: 2026-12-02 08:27 UTC
- Files: `vscode-extension/src/commands.ts`, `vscode-extension/src/executable.ts`, `vscode-extension/src/controller.ts`, `src/donelog/backends.py`, `src/donelog/connect.py`
- Tags: security, review, vscode

- 拡張の「インストール」ボタンが uv をフルパスで、シェルなしでホームから起動するようにした
- PATH のうち開いているフォルダの中は探さないようにした。donelog.path は .exe だけ受け付ける
- donelog ask は空の一時フォルダで claude を --setting-sources user 付きで動かすようにした
- 確認なしの初期化はテストのときだけにした。読み込みエラーを必ず画面に出すようにした
- PyPI の donelog の名前はまだ未登録。拡張を公開する前に登録が必要

## T-0017 タスクの状態を手で変える機能(CLI と VS Code 拡張)

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 13:32 UTC
- Updated: 2026-12-02 13:40 UTC
- Completed: 2026-12-02 13:40 UTC
- Tags: status, cli, vscode-extension

- CLI に `donelog status <ID> <todo|in_progress|done>` を追加(`--json` は task と changed を返す)
- VS Code 拡張に「状態を変える…」コマンドを追加。タスク横の矢印ボタン・右クリック・コマンドパレットから3つの状態を選べる
- 完了から戻すと完了日時が消えることを、Python のテスト(218件)と本物の VS Code のテスト(45件)で確認
- README・CHANGELOG・要件定義書(4.5 と新しい12章)を更新し、.vsix を作り直して VS Code に入れ直した

## T-0018 要件定義書から未着手タスクをまとめて登録する(S-02)

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 14:17 UTC
- Updated: 2026-12-02 14:39 UTC
- Completed: 2026-12-02 14:39 UTC
- Tags: mcp, todo, requirements

- MCP に add_todo_tasks を追加。未着手のタスクをまとめて登録し、記録にあるタイトルや同じ一覧の重複は飛ばす
- add_task は、同じタイトルの未着手・作業中タスクがあれば先へ進める(前には戻さない。元の要約は残す。reused を返す)
- AI への指示(MCP と CLAUDE.md)を「確かめる→始める→終える」の順に書き直した
- 本物の Claude Code に練習用の要件定義書を渡し、登録済みを飛ばして残りが未着手で登録されることを確認

## T-0019 完了タスクをAIが確かめる仕組み(S-03)

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 14:18 UTC
- Updated: 2026-12-02 14:39 UTC
- Completed: 2026-12-02 14:39 UTC
- Tags: mcp, verify, schema, vscode-extension

- DB をスキーマ2に上げた(verified_at・checked_at・check_note)。古い DB は開いたときに自動で1つのトランザクションで更新
- MCP に list_unverified_tasks と verify_task を追加。終わっていなければメモ付きで作業中に戻す
- 状態・要約・変更ファイルが変わったら確認済みを外す。読んでから書く処理は BEGIN IMMEDIATE でまとめた
- 拡張のサイドバーに「確認済み」、詳細画面に「AIの確認」と確認メモを出す
- わざとバグを入れた練習用フォルダで、本物の Claude Code が作業前に確かめ、日本語のメモで作業中に戻して許可を求めることを確認

## T-0020 Python 3.11 で MCP ツールが作れない問題を直した

- Status: done
- Source: ai (claude-code)
- Created: 2026-12-02 15:43 UTC
- Updated: 2026-12-02 15:43 UTC
- Completed: 2026-12-02 15:43 UTC
- Files: `src/donelog/mcp_server.py`, `pyproject.toml`, `uv.lock`
- Tags: ci, python311, mcp

- pydantic が Python 3.11 では typing.TypedDict を受け付けず、add_todo_tasks の入力の形が作れなかった(CI の 3.11 だけ失敗)
- TypedDict を typing_extensions から読むようにし、typing-extensions を依存に足した
- Python 3.11 と 3.14 の両方でテストが全部通り、CI の6ジョブすべて成功を確認
