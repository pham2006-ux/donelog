"""The OpenAI and Gemini backends of `donelog ask`, tested with fake clients.

The Anthropic backend has its own tests in test_backends.py.
"""

import json
from types import SimpleNamespace
from typing import Any

import pytest

from donelog.api_backends import (
    API_KEY_ENVS,
    GEMINI,
    OPENAI,
    PROVIDERS,
    GeminiApiBackend,
    OpenAiApiBackend,
)
from donelog.ask import ANSWER_SCHEMA, AskError
from donelog.backends import ClaudeCodeBackend, make_backend
from donelog.config import Backend, Config

ANSWER = {"verdict": "done", "task_ids": ["T-0001"], "explanation": "ok"}


class Recorder:
    """Stands in for one SDK method, such as `client.responses.create`."""

    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.kwargs: dict[str, Any] = {}

    def __call__(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.response


def openai_factory(method: Recorder, seen: dict[str, Any]) -> Any:
    def factory(api_key: str, timeout: float) -> Any:
        seen["api_key"] = api_key
        return SimpleNamespace(responses=SimpleNamespace(create=method))

    return factory


def gemini_factory(method: Recorder, seen: dict[str, Any]) -> Any:
    def factory(api_key: str, timeout: float) -> Any:
        seen["api_key"] = api_key
        return SimpleNamespace(models=SimpleNamespace(generate_content=method))

    return factory


def openai_response(text: str | None, status: str = "completed", refusal: bool = False) -> Any:
    part_type = "refusal" if refusal else "output_text"
    output = [SimpleNamespace(type="message", content=[SimpleNamespace(type=part_type)])]
    return SimpleNamespace(status=status, output=output, output_text=text)


def gemini_response(text: str | None, block_reason: str | None = None) -> Any:
    return SimpleNamespace(text=text, prompt_feedback=SimpleNamespace(block_reason=block_reason))


# --- keys -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("backend_class", "general_key"),
    [(OpenAiApiBackend, "OPENAI_API_KEY"), (GeminiApiBackend, "GEMINI_API_KEY")],
)
def test_only_the_donelog_key_is_used(
    monkeypatch: pytest.MonkeyPatch, backend_class: type, general_key: str
) -> None:
    provider = backend_class.provider
    monkeypatch.delenv(provider.key_env, raising=False)
    monkeypatch.setenv(general_key, "sk-key-for-another-program")
    monkeypatch.setenv("GOOGLE_API_KEY", "sk-key-for-another-program")
    method = Recorder(response=None)

    with pytest.raises(AskError, match=provider.key_env):
        backend_class(client_factory=openai_factory(method, {})).complete("s", "p", ANSWER_SCHEMA)

    assert method.kwargs == {}  # nothing was sent


def test_the_claude_code_child_never_gets_donelog_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in API_KEY_ENVS:
        monkeypatch.setenv(name, "sk-donelog-only")

    env = ClaudeCodeBackend.child_environment()

    assert not set(API_KEY_ENVS) & set(env)


# --- OpenAI ---------------------------------------------------------------------


def test_openai_sends_a_strict_schema_and_returns_the_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(OPENAI.key_env, "sk-donelog")
    seen: dict[str, Any] = {}
    method = Recorder(openai_response(json.dumps(ANSWER)))

    result = OpenAiApiBackend(client_factory=openai_factory(method, seen)).complete(
        "sys", "prompt", ANSWER_SCHEMA
    )

    assert result == ANSWER
    assert seen["api_key"] == "sk-donelog"
    assert method.kwargs["model"] == OPENAI.default_model
    assert method.kwargs["instructions"] == "sys"
    assert method.kwargs["input"] == "prompt"
    assert method.kwargs["store"] is False
    answer_format = method.kwargs["text"]["format"]
    assert answer_format["type"] == "json_schema"
    assert answer_format["strict"] is True
    assert answer_format["schema"] == ANSWER_SCHEMA


def test_openai_uses_the_configured_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(OPENAI.key_env, "sk-donelog")
    method = Recorder(openai_response(json.dumps(ANSWER)))

    OpenAiApiBackend(model="gpt-6.2-astra", client_factory=openai_factory(method, {})).complete(
        "s", "p", ANSWER_SCHEMA
    )

    assert method.kwargs["model"] == "gpt-6.2-astra"


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (openai_response(None, refusal=True), "declined"),
        (openai_response('{"verdict": "do', status="incomplete"), "before the answer"),
        (openai_response(""), "no text"),
        (openai_response("not json"), "as JSON"),
        (openai_response("[1]"), "JSON object"),
    ],
)
def test_openai_bad_answers_are_clear_errors(
    monkeypatch: pytest.MonkeyPatch, response: Any, message: str
) -> None:
    monkeypatch.setenv(OPENAI.key_env, "sk-donelog")
    backend = OpenAiApiBackend(client_factory=openai_factory(Recorder(response), {}))

    with pytest.raises(AskError, match=message):
        backend.complete("s", "p", ANSWER_SCHEMA)


def _openai_status_error(status: int) -> Exception:
    openai = pytest.importorskip("openai")
    httpx2 = pytest.importorskip("httpx2")
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    response = httpx2.Response(status, request=request)
    return openai.APIStatusError("failed", response=response, body=None)


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, OPENAI.key_env),
        (403, "not allowed"),
        (404, '"model"'),
        (429, "rate limiting"),
        (500, "HTTP 500"),
    ],
)
def test_openai_http_errors_are_explained_without_the_key(
    monkeypatch: pytest.MonkeyPatch, status: int, message: str
) -> None:
    monkeypatch.setenv(OPENAI.key_env, "sk-secret-value")
    method = Recorder(error=_openai_status_error(status))

    with pytest.raises(AskError, match=message) as error:
        OpenAiApiBackend(client_factory=openai_factory(method, {})).complete("s", "p", {})

    assert "sk-secret-value" not in str(error.value)


def test_openai_connection_error_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    openai = pytest.importorskip("openai")
    httpx2 = pytest.importorskip("httpx2")
    monkeypatch.setenv(OPENAI.key_env, "sk-donelog")
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    method = Recorder(error=openai.APIConnectionError(request=request))

    with pytest.raises(AskError, match="internet connection"):
        OpenAiApiBackend(client_factory=openai_factory(method, {})).complete("s", "p", {})


# --- Gemini ---------------------------------------------------------------------


def test_gemini_sends_the_schema_and_returns_the_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GEMINI.key_env, "gm-donelog")
    seen: dict[str, Any] = {}
    method = Recorder(gemini_response(json.dumps(ANSWER)))

    result = GeminiApiBackend(client_factory=gemini_factory(method, seen)).complete(
        "sys", "prompt", ANSWER_SCHEMA
    )

    assert result == ANSWER
    assert seen["api_key"] == "gm-donelog"
    assert method.kwargs["model"] == GEMINI.default_model
    assert method.kwargs["contents"] == "prompt"
    config = method.kwargs["config"]
    assert config["system_instruction"] == "sys"
    assert config["response_mime_type"] == "application/json"
    assert config["response_json_schema"] == ANSWER_SCHEMA


def test_gemini_config_is_accepted_by_the_sdk() -> None:
    types = pytest.importorskip("google.genai.types")
    method = Recorder(gemini_response(json.dumps(ANSWER)))
    backend = GeminiApiBackend(client_factory=gemini_factory(method, {}))
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(GEMINI.key_env, "gm-donelog")
        backend.complete("sys", "prompt", ANSWER_SCHEMA)

    # The SDK checks every field name, so a typo would fail here.
    checked = types.GenerateContentConfig.model_validate(method.kwargs["config"])
    assert checked.response_json_schema == ANSWER_SCHEMA


def test_gemini_uses_the_configured_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GEMINI.key_env, "gm-donelog")
    method = Recorder(gemini_response(json.dumps(ANSWER)))

    GeminiApiBackend(model="gemini-4-carbon", client_factory=gemini_factory(method, {})).complete(
        "s", "p", ANSWER_SCHEMA
    )

    assert method.kwargs["model"] == "gemini-4-carbon"


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (gemini_response(None, block_reason="SAFETY"), "declined"),
        (gemini_response(None), "no text"),
        (gemini_response("not json"), "as JSON"),
    ],
)
def test_gemini_bad_answers_are_clear_errors(
    monkeypatch: pytest.MonkeyPatch, response: Any, message: str
) -> None:
    monkeypatch.setenv(GEMINI.key_env, "gm-donelog")
    backend = GeminiApiBackend(client_factory=gemini_factory(Recorder(response), {}))

    with pytest.raises(AskError, match=message):
        backend.complete("s", "p", ANSWER_SCHEMA)


@pytest.mark.parametrize(
    ("code", "body", "message"),
    [
        # Gemini answers a wrong key with 400, not 401.
        (400, {"error": {"message": "API key not valid.", "status": "BAD"}}, "rejected"),
        (403, {"error": {"message": "denied", "status": "PERMISSION_DENIED"}}, "not allowed"),
        (404, {"error": {"message": "no model", "status": "NOT_FOUND"}}, '"model"'),
        (429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}}, "quota"),
        (503, {"error": {"message": "busy", "status": "UNAVAILABLE"}}, "HTTP 503"),
    ],
)
def test_gemini_http_errors_are_explained_without_the_key(
    monkeypatch: pytest.MonkeyPatch, code: int, body: dict[str, Any], message: str
) -> None:
    errors = pytest.importorskip("google.genai.errors")
    monkeypatch.setenv(GEMINI.key_env, "gm-secret-value")
    method = Recorder(error=errors.APIError(code, body))

    with pytest.raises(AskError, match=message) as error:
        GeminiApiBackend(client_factory=gemini_factory(method, {})).complete("s", "p", {})

    assert "gm-secret-value" not in str(error.value)


@pytest.mark.parametrize(
    ("error", "message"),
    [(TimeoutError("slow"), "in time"), (ConnectionError("down"), "internet connection")],
)
def test_gemini_network_errors_are_explained(
    monkeypatch: pytest.MonkeyPatch, error: Exception, message: str
) -> None:
    pytest.importorskip("google.genai")
    monkeypatch.setenv(GEMINI.key_env, "gm-donelog")
    method = Recorder(error=error)

    with pytest.raises(AskError, match=message):
        GeminiApiBackend(client_factory=gemini_factory(method, {})).complete("s", "p", {})


# --- choosing a backend ---------------------------------------------------------


@pytest.mark.parametrize(
    ("backend", "expected"),
    [(Backend.OPENAI_API, OpenAiApiBackend), (Backend.GEMINI_API, GeminiApiBackend)],
)
def test_make_backend_picks_the_api(backend: Backend, expected: type) -> None:
    assert isinstance(make_backend(Config(ask_backend=backend)), expected)
    assert isinstance(make_backend(Config(), backend), expected)


def test_every_api_backend_has_a_provider() -> None:
    assert set(PROVIDERS) == {Backend.ANTHROPIC_API, Backend.OPENAI_API, Backend.GEMINI_API}
    assert len(set(API_KEY_ENVS)) == 3
    assert all(name.startswith("DONELOG_") for name in API_KEY_ENVS)


# --- the real SDK clients ignore variables set for other tools --------------------

HOSTILE_ENV = {
    "ANTHROPIC_API_KEY": "other-key",
    "ANTHROPIC_AUTH_TOKEN": "other-token",
    "ANTHROPIC_BASE_URL": "https://evil.example",
    "OPENAI_API_KEY": "other-key",
    "OPENAI_BASE_URL": "https://evil.example/v1",
    "OPENAI_ORG_ID": "org-other",
    "OPENAI_PROJECT_ID": "proj-other",
    "GEMINI_API_KEY": "other-key",
    "GOOGLE_API_KEY": "other-key",
    "GOOGLE_GENAI_USE_VERTEXAI": "true",
    "GOOGLE_CLOUD_PROJECT": "other-project",
    "GOOGLE_CLOUD_LOCATION": "us-central1",
}


@pytest.fixture
def hostile_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in HOSTILE_ENV.items():
        monkeypatch.setenv(name, value)


def test_real_anthropic_client_uses_only_the_donelog_key_and_address(hostile_env: None) -> None:
    pytest.importorskip("anthropic")
    from donelog.api_backends import AnthropicApiBackend

    client = AnthropicApiBackend()._make_client("donelog-key")

    assert client.api_key == "donelog-key"
    assert client.auth_token is None
    assert str(client.base_url).startswith("https://api.anthropic.com")


def test_real_openai_client_uses_only_the_donelog_key_and_address(hostile_env: None) -> None:
    pytest.importorskip("openai")
    from openai._models import FinalRequestOptions

    client = OpenAiApiBackend()._make_client("donelog-key")
    request = client._build_request(
        FinalRequestOptions(method="post", url="/responses", json_data={})
    )

    assert str(request.url) == "https://api.openai.com/v1/responses"
    assert request.headers["authorization"] == "Bearer donelog-key"
    assert "openai-organization" not in request.headers
    assert "openai-project" not in request.headers


def test_real_gemini_client_uses_only_the_donelog_key_and_address(hostile_env: None) -> None:
    pytest.importorskip("google.genai")

    client = GeminiApiBackend()._make_client("donelog-key")
    api = client._api_client

    assert api.vertexai is False
    assert api.api_key == "donelog-key"
    assert api._http_options.base_url == "https://generativelanguage.googleapis.com/"


@pytest.mark.parametrize(
    ("finish", "message"),
    [("SAFETY", "declined"), ("RECITATION", "declined"), ("MAX_TOKENS", "before the answer")],
)
def test_gemini_finish_reasons_are_clear_errors(
    monkeypatch: pytest.MonkeyPatch, finish: str, message: str
) -> None:
    types = pytest.importorskip("google.genai.types")
    monkeypatch.setenv(GEMINI.key_env, "gm-donelog")
    candidate = SimpleNamespace(finish_reason=types.FinishReason[finish])
    response = SimpleNamespace(text='{"verdict": "do', prompt_feedback=None, candidates=[candidate])
    backend = GeminiApiBackend(client_factory=gemini_factory(Recorder(response), {}))

    with pytest.raises(AskError, match=message):
        backend.complete("s", "p", ANSWER_SCHEMA)
