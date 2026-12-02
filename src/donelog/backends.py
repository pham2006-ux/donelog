"""AI backends for `donelog ask`.

- ClaudeCodeBackend runs the installed Claude Code in non-interactive mode
  (`claude -p`). It removes ANTHROPIC_API_KEY (and other variables that switch
  billing) from the child process, so Claude Code always uses the user's
  Pro/Max plan instead of pay-per-use API billing.
- AnthropicApiBackend calls the Anthropic API with the key in
  DONELOG_ANTHROPIC_API_KEY. It needs the optional `anthropic` package.

Neither backend reads or creates .env files.
"""

import json
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from donelog.ask import AskBackend, AskError
from donelog.config import Backend, Config
from donelog.process import (
    check_batch_arguments,
    find_executable,
    is_batch_file,
    run_with_timeout,
)

API_KEY_ENV = "DONELOG_ANTHROPIC_API_KEY"
DEFAULT_API_MODEL = "claude-opus-5-5"
DEFAULT_TIMEOUT_SECONDS = 120

# Removed from the environment of the Claude Code that donelog starts:
# - variables that would make Claude Code bill an API key or a cloud provider
#   instead of the Pro/Max plan,
# - donelog's own API key, which Claude Code does not need,
# - variables that mark "running inside another Claude Code session".
_REMOVED_CHILD_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    API_KEY_ENV,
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
                'or set "ask_backend" to "anthropic-api" in .donelog/config.json.'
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


class AnthropicApiBackend:
    """Answer with the Anthropic API (pay per use, key from DONELOG_ANTHROPIC_API_KEY)."""

    def __init__(
        self,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        client_factory: Callable[[str, float], Any] | None = None,
    ) -> None:
        self._model = model or DEFAULT_API_MODEL
        self._timeout = timeout
        self._client_factory = client_factory

    def _make_client(self, api_key: str) -> Any:
        if self._client_factory is not None:
            return self._client_factory(api_key, self._timeout)
        try:
            import anthropic
        except ImportError as error:
            raise AskError(
                "The anthropic-api backend needs the optional `anthropic` package. "
                'Reinstall donelog with it, for example: uv tool install --reinstall ".[api]"'
            ) from error
        # Pass the key explicitly so the SDK never falls back to ANTHROPIC_API_KEY.
        return anthropic.Anthropic(api_key=api_key, timeout=self._timeout, max_retries=2)

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        api_key = os.environ.get(API_KEY_ENV, "").strip()
        if not api_key:
            raise AskError(
                f"Set the {API_KEY_ENV} environment variable to use the anthropic-api backend."
            )
        client = self._make_client(api_key)
        try:
            response = client.beta.messages.create(
                model=self._model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "medium",
                    "format": {"type": "json_schema", "schema": dict(schema)},
                },
            )
        except Exception as error:
            raise AskError(_describe_api_error(error)) from error

        if getattr(response, "stop_reason", None) == "refusal":
            raise AskError("Claude declined to answer this question.")
        text = next(
            (block.text for block in response.content if getattr(block, "type", "") == "text"),
            None,
        )
        if text is None:
            raise AskError("The Anthropic API returned no text.")
        try:
            parsed = json.loads(text)
        except ValueError as error:
            raise AskError("The Anthropic API did not return the answer as JSON.") from error
        if not isinstance(parsed, dict):
            raise AskError("The Anthropic API did not return the answer as a JSON object.")
        return parsed


def _describe_api_error(error: Exception) -> str:
    """Explain an Anthropic SDK error in plain words (without the API key)."""
    try:
        import anthropic
    except ImportError:  # only reachable with a custom client_factory in tests
        return f"The Anthropic API request failed: {type(error).__name__}"

    if isinstance(error, anthropic.AuthenticationError):
        return f"The API key in {API_KEY_ENV} was rejected. Check that it is correct."
    if isinstance(error, anthropic.PermissionDeniedError):
        return "This API key is not allowed to use this model."
    if isinstance(error, anthropic.NotFoundError):
        return 'The model was not found. Check "model" in .donelog/config.json.'
    if isinstance(error, anthropic.RateLimitError):
        return "The Anthropic API is rate limiting requests. Please try again later."
    if isinstance(error, anthropic.APIStatusError):
        return f"The Anthropic API returned an error (HTTP {error.status_code})."
    if isinstance(error, anthropic.APITimeoutError):
        return "The Anthropic API did not answer in time. Please try again."
    if isinstance(error, anthropic.APIConnectionError):
        return "Could not reach the Anthropic API. Check your internet connection."
    return f"The Anthropic API request failed: {type(error).__name__}"


def make_backend(config: Config, override: Backend | None = None) -> AskBackend:
    """Create the backend chosen by `override` or by the project's config."""
    choice = override or config.ask_backend
    if choice is Backend.ANTHROPIC_API:
        return AnthropicApiBackend(model=config.model)
    return ClaudeCodeBackend(model=config.model)
