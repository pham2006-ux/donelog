"""AI backends for `donelog ask`.

- ClaudeCodeBackend runs the installed Claude Code in non-interactive mode
  (`claude -p`). It removes ANTHROPIC_API_KEY (and other variables that switch
  billing) from the child process, so Claude Code always uses the user's
  Pro/Max plan instead of pay-per-use API billing.
- The pay-per-use API backends (Anthropic, OpenAI, Gemini) live in
  donelog.api_backends. Each reads its key from a donelog-only variable.

No backend reads or creates .env files.
"""

import json
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from donelog.api_backends import (
    ANTHROPIC,
    API_KEY_ENVS,
    PROVIDERS,
    AnthropicApiBackend,
    GeminiApiBackend,
    OpenAiApiBackend,
    make_api_backend,
)
from donelog.ask import AskBackend, AskError
from donelog.config import Backend, Config
from donelog.process import (
    check_batch_arguments,
    find_executable,
    is_batch_file,
    run_with_timeout,
)

# Kept so older imports of these names keep working.
API_KEY_ENV = ANTHROPIC.key_env
DEFAULT_API_MODEL = ANTHROPIC.default_model
DEFAULT_TIMEOUT_SECONDS = 120

__all__ = [
    "API_KEY_ENV",
    "DEFAULT_API_MODEL",
    "AnthropicApiBackend",
    "ClaudeCodeBackend",
    "GeminiApiBackend",
    "OpenAiApiBackend",
    "make_backend",
]

# Removed from the environment of the Claude Code that donelog starts:
# - variables that would make Claude Code bill an API key or a cloud provider
#   instead of the Pro/Max plan,
# - donelog's own API keys, which Claude Code does not need,
# - variables that mark "running inside another Claude Code session".
_REMOVED_CHILD_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    *API_KEY_ENVS,
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
)

Runner = Callable[..., subprocess.CompletedProcess[str]]


def _tail(text: str, limit: int = 500) -> str:
    text = text.strip()
    return text if len(text) <= limit else "…" + text[-limit:]


class ClaudeCodeBackend:
    """Answer with `claude -p` (uses the Claude plan, no API key)."""

    def __init__(
        self,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        executable: str | None = None,
        runner: Runner = run_with_timeout,
    ) -> None:
        self._model = model
        self._timeout = timeout
        self._executable = executable
        self._runner = runner

    def build_command(self, executable: str, system: str, schema: Mapping[str, Any]) -> list[str]:
        # Everything that varies (tasks, question, instructions) goes through
        # stdin. On Windows `claude` is often a .cmd file, and cmd.exe would
        # mangle arguments that contain characters such as & | % ^ or newlines.
        command = [
            executable,
            "-p",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema, separators=(",", ":")),
            "--tools",
            "",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--system-prompt",
            system,
            "--settings",
            json.dumps({"disableAllHooks": True}, separators=(",", ":")),
            # Only the user's own settings: a project's .claude/settings.json
            # could change the API endpoint or environment of this request.
            "--setting-sources",
            "user",
        ]
        if self._model:
            command += ["--model", self._model]
        if is_batch_file(executable):
            check_batch_arguments(command[1:])
        return command

    @staticmethod
    def child_environment() -> dict[str, str]:
        env = dict(os.environ)
        for name in _REMOVED_CHILD_ENV:
            env.pop(name, None)
        return env

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        executable = self._executable or find_executable("claude")
        if executable is None:
            raise AskError(
                "Claude Code (the `claude` command) was not found. Install Claude Code, "
                'or set "ask_backend" to an API backend (such as "anthropic-api") '
                "in .donelog/config.json."
            )
        try:
            command = self.build_command(executable, system, schema)
        except ValueError as error:
            raise AskError(f"Refusing to run Claude Code: {error}") from error
        try:
            # An empty folder, so no project CLAUDE.md or settings are picked up.
            with tempfile.TemporaryDirectory(prefix="donelog-ask-") as workdir:
                completed = self._runner(
                    command,
                    input=prompt,
                    timeout=self._timeout,
                    env=self.child_environment(),
                    cwd=Path(workdir),
                )
        except subprocess.TimeoutExpired as error:
            raise AskError(
                f"Claude Code did not answer within {self._timeout:.0f} seconds."
            ) from error
        except OSError as error:
            raise AskError(f"Could not start Claude Code: {error}") from error

        if completed.returncode != 0:
            detail = _tail(completed.stderr or completed.stdout or "")
            raise AskError(
                f"Claude Code exited with code {completed.returncode}. "
                "If you are not logged in, run `claude` once and log in."
                + (f"\n{detail}" if detail else "")
            )
        return self._parse_output(completed.stdout)

    @staticmethod
    def _parse_output(stdout: str) -> Mapping[str, Any]:
        try:
            envelope = json.loads(stdout)
        except ValueError as error:
            message = f"Claude Code returned output that is not JSON: {_tail(stdout)}"
            raise AskError(message) from error
        if not isinstance(envelope, dict):
            raise AskError("Claude Code returned an unexpected result.")
        if envelope.get("is_error"):
            raise AskError(f"Claude Code reported an error: {_tail(str(envelope.get('result')))}")

        structured = envelope.get("structured_output")
        if isinstance(structured, dict):
            return structured
        try:
            parsed = json.loads(str(envelope.get("result", "")))
        except ValueError as error:
            raise AskError("Claude Code did not return the answer as JSON.") from error
        if not isinstance(parsed, dict):
            raise AskError("Claude Code did not return the answer as a JSON object.")
        return parsed


def make_backend(config: Config, override: Backend | None = None) -> AskBackend:
    """Create the backend chosen by `override` or by the project's config."""
    choice = override or config.ask_backend
    if choice in PROVIDERS:
        return make_api_backend(choice, config.model)
    return ClaudeCodeBackend(model=config.model)
