"""Per-project settings in `.donelog/config.json`.

Example:
    {"ask_backend": "claude-code", "model": null}

`ask_backend` chooses which AI answers `donelog ask`:
- "claude-code" (default): runs the installed Claude Code (`claude -p`) within
  your Pro/Max plan. No API key, no extra cost.
- "anthropic-api": calls the Anthropic API (Claude) with the key in the
  DONELOG_ANTHROPIC_API_KEY environment variable (pay per use).
- "openai-api": calls the OpenAI API with DONELOG_OPENAI_API_KEY (pay per use).
- "gemini-api": calls the Gemini API with DONELOG_GEMINI_API_KEY (pay per use).

`model` is optional. When null, Claude Code uses its own default model and each
API backend uses its own default (see donelog.api_backends).
"""

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from donelog.project import DONELOG_DIRNAME

CONFIG_FILENAME = "config.json"
# Model names such as "claude-opus-5-5", "sonnet" or "claude-sonnet-5-5[1m]".
_MODEL_NAME = re.compile(r"^[A-Za-z0-9._:\-\[\]]{1,100}$")


class Backend(StrEnum):
    CLAUDE_CODE = "claude-code"
    ANTHROPIC_API = "anthropic-api"
    OPENAI_API = "openai-api"
    GEMINI_API = "gemini-api"


class ConfigError(Exception):
    """Raised when config.json cannot be read or has invalid values."""


@dataclass(frozen=True)
class Config:
    ask_backend: Backend = Backend.CLAUDE_CODE
    model: str | None = None


def config_path_for(project_root: Path) -> Path:
    return project_root / DONELOG_DIRNAME / CONFIG_FILENAME


def load_config(project_root: Path) -> Config:
    path = config_path_for(project_root)
    if not path.exists():
        return Config()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError(f"Could not read {path}: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a JSON object.")

    backend_name = data.get("ask_backend", Backend.CLAUDE_CODE.value)
    try:
        backend = Backend(backend_name)
    except ValueError as error:
        choices = ", ".join(f'"{b.value}"' for b in Backend)
        raise ConfigError(
            f'Unknown ask_backend "{backend_name}" in {path}. Use one of: {choices}.'
        ) from error

    model = data.get("model")
    if model is not None and (not isinstance(model, str) or not _MODEL_NAME.match(model)):
        raise ConfigError(
            f'"model" in {path} must be null or a model name such as "claude-opus-5-5".'
        )
    return Config(ask_backend=backend, model=model)


def write_default_config(project_root: Path) -> bool:
    """Create config.json with default values. Return False if it already exists."""
    path = config_path_for(project_root)
    if path.exists():
        return False
    defaults = {"ask_backend": Backend.CLAUDE_CODE.value, "model": None}
    path.write_text(json.dumps(defaults, indent=2) + "\n", encoding="utf-8", newline="\n")
    return True
