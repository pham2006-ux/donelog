# Contributing to donelog

Thank you for your interest in donelog! Bug reports, ideas and pull requests are all welcome.
Issues may be written in English or Japanese (日本語でも大丈夫です).

## Reporting a bug

Open an [issue](https://github.com/pham2006-ux/tasklog_forEasyDevelop/issues) and include:

1. **What you did**: the exact command, for example `donelog search 認証`.
2. **What you expected** to happen.
3. **What happened instead**: copy the full output or error message.
4. **Your environment**: the output of `donelog --version`, your OS (e.g. Windows 11), your terminal (PowerShell, VS Code, ...), and your Python version (`python --version`).

Please remove anything private before posting: API keys, file paths you don't want to share, and task contents.
Never paste the value of `DONELOG_ANTHROPIC_API_KEY` or any other key.

## Suggesting a feature

Open an issue and describe:

- **Who** would use it and **when**.
- **What problem** it solves today.
- **What would count as solved**: what you would type and what you would see.

Small, concrete examples help a lot.

## Making a pull request

1. Fork the repository and create a branch from `main`.
2. Set up the development environment (you need [uv](https://docs.astral.sh/uv/)):

   ```sh
   uv sync --all-extras
   ```

3. Make your change and add tests for it in `tests/`. Tests must not call a real AI; replace it with a fake as in `tests/test_ask.py`.
4. Check that everything passes:

   ```sh
   uv run pytest
   uv run ruff check .
   uv run ruff format --check .
   ```

   For the VS Code extension (you also need Node.js 20 or later):

   ```sh
   cd vscode-extension
   npm ci
   npm test        # builds, then runs the tests inside a downloaded VS Code
   ```

   The extension tests use the real `donelog` CLI from the repository's `.venv`, so run `uv sync` first. Press F5 in VS Code with the `vscode-extension` folder open to try your change.

5. Add a line to the `[Unreleased]` section of [CHANGELOG.md](CHANGELOG.md) (or [vscode-extension/CHANGELOG.md](vscode-extension/CHANGELOG.md)).
6. Open the pull request and explain what changed and why. GitHub Actions runs the tests on Windows and Ubuntu.

Commit messages use the form `type: short description`, where `type` is one of
`feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `perf`, `ci`.

## Ground rules

- donelog keeps all data on the user's machine and sends no telemetry. Only `donelog ask` talks to an AI, and only with the backend the user chose.
- donelog must not create or read `.env` files. API keys come only from environment variables.
- Windows is a first-class platform: keep paths, encodings (UTF-8) and line endings portable.
