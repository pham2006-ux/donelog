import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from conftest import InvokeCli

from donelog.config import Backend, Config, ConfigError, config_path_for, load_config


class FakeBackend:
    def __init__(self, reply: Mapping[str, Any]) -> None:
        self.reply = reply
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        self.prompts.append(prompt)
        return self.reply


@pytest.fixture
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace the real AI in `donelog ask`; returns what the CLI asked for."""
    state: dict[str, Any] = {"reply": {"verdict": "not_found", "task_ids": [], "explanation": ""}}

    def fake_make_backend(config: Config, override: Backend | None = None) -> FakeBackend:
        state["config"] = config
        state["override"] = override
        state["backend"] = FakeBackend(state["reply"])
        return state["backend"]

    monkeypatch.setattr("donelog.cli.make_backend", fake_make_backend)
    return state


# --- config ---------------------------------------------------------------------


def test_init_writes_default_config(initialized: Path) -> None:
    data = json.loads(config_path_for(initialized).read_text(encoding="utf-8"))

    assert data == {"ask_backend": "claude-code", "model": None}


def test_missing_config_means_defaults(tmp_path: Path) -> None:
    assert load_config(tmp_path) == Config()


def test_config_switches_backend_and_model(initialized: Path) -> None:
    config_path_for(initialized).write_text(
        '{"ask_backend": "anthropic-api", "model": "claude-sonnet-5-5"}', encoding="utf-8"
    )

    config = load_config(initialized)

    assert config.ask_backend is Backend.ANTHROPIC_API
    assert config.model == "claude-sonnet-5-5"


@pytest.mark.parametrize(
    "content",
    [
        '{"ask_backend": "gpt"}',
        "not json",
        "[]",
        '{"model": 42}',
        '{"model": "x&calc"}',
        '{"model": ""}',
    ],
)
def test_invalid_config_is_reported(initialized: Path, content: str) -> None:
    config_path_for(initialized).write_text(content, encoding="utf-8")

    with pytest.raises(ConfigError):
        load_config(initialized)


# --- donelog ask ------------------------------------------------------------------


def test_ask_prints_verdict_explanation_and_evidence(
    initialized: Path, cli: InvokeCli, fake_ai: dict[str, Any]
) -> None:
    cli("add", "ログイン機能を作った", "--status", "done")
    fake_ai["reply"] = {
        "verdict": "done",
        "task_ids": ["T-0001", "T-0042"],
        "explanation": "T-0001 で完了しています。",
    }

    result = cli("ask", "ログイン機能って終わった？")

    assert result.exit_code == 0, result.output
    assert "Answer: Done" in result.output
    assert "T-0001 で完了しています。" in result.output
    assert "Evidence:" in result.output
    assert "ログイン機能を作った" in result.output
    assert "Removed 1 task ID" in result.stderr
    assert "T-0042" not in result.output  # a made-up ID is never displayed


def test_ask_accepts_question_without_quotes(
    initialized: Path, cli: InvokeCli, fake_ai: dict[str, Any]
) -> None:
    cli("add", "Login")

    cli("ask", "is", "login", "done?")

    assert "Question: is login done?" in fake_ai["backend"].prompts[0]


def test_ask_not_recorded(initialized: Path, cli: InvokeCli, fake_ai: dict[str, Any]) -> None:
    cli("add", "Unrelated")

    result = cli("ask", "Is the payment page done?")

    assert "Answer: Not recorded" in result.output
    assert "Evidence: none" in result.output


def test_ask_backend_option_overrides_config(
    initialized: Path, cli: InvokeCli, fake_ai: dict[str, Any]
) -> None:
    cli("add", "Login")

    cli("ask", "--backend", "anthropic-api", "login?")

    assert fake_ai["override"] is Backend.ANTHROPIC_API


@pytest.mark.parametrize("name", ["openai-api", "gemini-api"])
def test_ask_backend_option_accepts_openai_and_gemini(
    initialized: Path, cli: InvokeCli, fake_ai: dict[str, Any], name: str
) -> None:
    cli("add", "Login")

    cli("ask", "--backend", name, "login?")

    assert fake_ai["override"] is Backend(name)


def test_ask_reports_backend_errors(
    initialized: Path, cli: InvokeCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli("add", "Login")
    monkeypatch.setattr("donelog.backends.find_executable", lambda name: None)

    result = cli("ask", "login?")

    assert result.exit_code == 1
    assert "Claude Code (the `claude` command) was not found" in result.output


def test_ask_without_init_explains_setup(project: Path, cli: InvokeCli) -> None:
    result = cli("ask", "anything?")

    assert result.exit_code == 1
    assert "donelog init" in result.output


def test_ask_reports_broken_config(initialized: Path, cli: InvokeCli) -> None:
    config_path_for(initialized).write_text("{broken", encoding="utf-8")

    result = cli("ask", "anything?")

    assert result.exit_code == 1
    assert "config.json" in result.output
