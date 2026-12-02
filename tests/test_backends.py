import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from donelog.ask import ANSWER_SCHEMA, AskError
from donelog.backends import (
    API_KEY_ENV,
    DEFAULT_API_MODEL,
    AnthropicApiBackend,
    ClaudeCodeBackend,
    make_backend,
)
from donelog.config import Backend, Config

ANSWER = {"verdict": "done", "task_ids": ["T-0001"], "explanation": "ok"}


class FakeRunner:
    """Replaces subprocess.run and records how it was called."""

    def __init__(self, stdout: str = "", returncode: int = 0, stderr: str = "") -> None:
        self.result = subprocess.CompletedProcess([], returncode, stdout, stderr)
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append((command, kwargs))
        return self.result


def claude_output(**fields: Any) -> str:
    return json.dumps({"is_error": False, "subtype": "success", **fields})


# --- claude-code ----------------------------------------------------------------


def test_claude_code_sends_prompt_on_stdin_with_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = FakeRunner(claude_output(structured_output=ANSWER))
    backend = ClaudeCodeBackend(executable="claude", runner=runner)

    result = backend.complete("system text", "prompt with & | % ^ and\nnewlines", ANSWER_SCHEMA)

    assert result == ANSWER
    ((command, kwargs),) = runner.calls
    assert command[:2] == ["claude", "-p"]
    assert json.loads(command[command.index("--json-schema") + 1]) == ANSWER_SCHEMA
    assert command[command.index("--tools") + 1] == ""
    assert "--no-session-persistence" in command
    assert kwargs["input"] == "prompt with & | % ^ and\nnewlines"
    assert all("\n" not in part for part in command)


def test_claude_code_ignores_project_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    runner = FakeRunner(claude_output(structured_output=ANSWER))

    ClaudeCodeBackend(executable="claude", runner=runner).complete("s", "p", ANSWER_SCHEMA)

    ((command, kwargs),) = runner.calls
    assert command[command.index("--setting-sources") + 1] == "user"
    assert kwargs["cwd"] != tmp_path  # an empty temporary folder, not the project
    assert not Path(kwargs["cwd"]).exists()  # removed afterwards


def test_claude_code_removes_api_key_from_child_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-be-used")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-should-not-be-used")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    monkeypatch.setenv(API_KEY_ENV, "sk-donelog-only")
    monkeypatch.setenv("DONELOG_TEST_KEEP", "yes")
    runner = FakeRunner(claude_output(structured_output=ANSWER))

    ClaudeCodeBackend(executable="claude", runner=runner).complete("s", "p", ANSWER_SCHEMA)

    env = runner.calls[0][1]["env"]
    assert "ANTHROPIC_API_KEY" not in env
    assert "ANTHROPIC_AUTH_TOKEN" not in env
    assert "CLAUDECODE" not in env
    assert "CLAUDE_CODE_USE_BEDROCK" not in env
    assert API_KEY_ENV not in env
    assert env["DONELOG_TEST_KEEP"] == "yes"


def test_claude_code_passes_model_when_configured() -> None:
    runner = FakeRunner(claude_output(structured_output=ANSWER))

    ClaudeCodeBackend(model="sonnet", executable="claude", runner=runner).complete(
        "s", "p", ANSWER_SCHEMA
    )

    command = runner.calls[0][0]
    assert command[command.index("--model") + 1] == "sonnet"


def test_claude_code_reads_json_from_result_when_no_structured_output() -> None:
    runner = FakeRunner(claude_output(result=json.dumps(ANSWER)))

    result = ClaudeCodeBackend(executable="claude", runner=runner).complete("s", "p", {})

    assert result == ANSWER


def test_claude_code_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("donelog.backends.find_executable", lambda name: None)

    with pytest.raises(AskError, match="not found"):
        ClaudeCodeBackend(runner=FakeRunner()).complete("s", "p", {})


def test_claude_code_nonzero_exit_explains_login() -> None:
    runner = FakeRunner(returncode=1, stderr="Invalid API key · Please run /login")

    with pytest.raises(AskError, match="log in") as error:
        ClaudeCodeBackend(executable="claude", runner=runner).complete("s", "p", {})

    assert "Please run /login" in str(error.value)


def test_claude_code_timeout() -> None:
    def slow_runner(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    backend = ClaudeCodeBackend(timeout=5, executable="claude", runner=slow_runner)

    with pytest.raises(AskError, match="within 5 seconds"):
        backend.complete("s", "p", {})


def test_claude_code_reported_error() -> None:
    runner = FakeRunner(json.dumps({"is_error": True, "result": "Credit balance is too low"}))

    with pytest.raises(AskError, match="Credit balance"):
        ClaudeCodeBackend(executable="claude", runner=runner).complete("s", "p", {})


def test_claude_code_output_that_is_not_json() -> None:
    with pytest.raises(AskError, match="not JSON"):
        ClaudeCodeBackend(executable="claude", runner=FakeRunner("oops")).complete("s", "p", {})


# --- anthropic-api --------------------------------------------------------------


class FakeMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return self.response


def fake_client_factory(response: Any, seen: dict[str, Any]) -> Any:
    messages = FakeMessages(response)

    def factory(api_key: str, timeout: float) -> Any:
        seen["api_key"] = api_key
        seen["messages"] = messages
        return SimpleNamespace(beta=SimpleNamespace(messages=messages))

    return factory


def text_response(text: str, stop_reason: str = "end_turn") -> Any:
    return SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]
    )


def test_api_requires_donelog_specific_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(API_KEY_ENV, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-general-key")

    with pytest.raises(AskError, match=API_KEY_ENV):
        AnthropicApiBackend().complete("s", "p", ANSWER_SCHEMA)


def test_api_sends_schema_and_returns_parsed_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(API_KEY_ENV, "sk-donelog")
    seen: dict[str, Any] = {}
    factory = fake_client_factory(text_response(json.dumps(ANSWER)), seen)

    result = AnthropicApiBackend(client_factory=factory).complete("sys", "prompt", ANSWER_SCHEMA)

    assert result == ANSWER
    assert seen["api_key"] == "sk-donelog"
    kwargs = seen["messages"].kwargs
    assert kwargs["model"] == DEFAULT_API_MODEL
    assert kwargs["system"] == "sys"
    assert kwargs["messages"] == [{"role": "user", "content": "prompt"}]
    assert kwargs["output_config"]["format"] == {"type": "json_schema", "schema": ANSWER_SCHEMA}


def test_api_uses_configured_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(API_KEY_ENV, "sk-donelog")
    seen: dict[str, Any] = {}
    factory = fake_client_factory(text_response(json.dumps(ANSWER)), seen)

    AnthropicApiBackend(model="claude-sonnet-5-5", client_factory=factory).complete("s", "p", {})

    assert seen["messages"].kwargs["model"] == "claude-sonnet-5-5"


def test_api_refusal_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(API_KEY_ENV, "sk-donelog")
    factory = fake_client_factory(text_response("", stop_reason="refusal"), {})

    with pytest.raises(AskError, match="declined"):
        AnthropicApiBackend(client_factory=factory).complete("s", "p", {})


def test_api_error_message_does_not_contain_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    anthropic = pytest.importorskip("anthropic")
    monkeypatch.setenv(API_KEY_ENV, "sk-secret-value")

    class FailingMessages:
        def create(self, **kwargs: Any) -> Any:
            raise anthropic.APIConnectionError(request=None)  # type: ignore[arg-type]

    def factory(api_key: str, timeout: float) -> Any:
        return SimpleNamespace(beta=SimpleNamespace(messages=FailingMessages()))

    with pytest.raises(AskError) as error:
        AnthropicApiBackend(client_factory=factory).complete("s", "p", {})

    assert "internet connection" in str(error.value)
    assert "sk-secret-value" not in str(error.value)


# --- choosing a backend ---------------------------------------------------------


def test_make_backend_uses_config_and_override() -> None:
    assert isinstance(make_backend(Config()), ClaudeCodeBackend)
    assert isinstance(make_backend(Config(ask_backend=Backend.ANTHROPIC_API)), AnthropicApiBackend)
    assert isinstance(make_backend(Config(), Backend.ANTHROPIC_API), AnthropicApiBackend)


def test_claude_code_refuses_unsafe_arguments_for_batch_files() -> None:
    runner = FakeRunner(claude_output(structured_output=ANSWER))
    backend = ClaudeCodeBackend(model="x&calc", executable="C:/npm/claude.cmd", runner=runner)

    with pytest.raises(AskError, match="Refusing"):
        backend.complete("s", "p", ANSWER_SCHEMA)

    assert runner.calls == []


def test_claude_code_default_arguments_are_safe_for_batch_files() -> None:
    runner = FakeRunner(claude_output(structured_output=ANSWER))

    ClaudeCodeBackend(executable="C:/npm/claude.cmd", runner=runner).complete(
        "You answer questions about a task log. Follow the instructions in the user message.",
        "p",
        ANSWER_SCHEMA,
    )

    assert len(runner.calls) == 1
