"""Pay-per-use AI APIs for `donelog ask`: Anthropic (Claude), OpenAI and Gemini.

Each backend reads its key from a donelog-only environment variable, never from
the variable the provider's own tools use (ANTHROPIC_API_KEY, OPENAI_API_KEY,
GEMINI_API_KEY ...). A key set for another program is therefore never billed by
accident. The key is passed to the SDK explicitly and never appears in errors.

None of the backends reads or creates .env files.
"""

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from donelog.ask import AskBackend, AskError
from donelog.config import Backend

DEFAULT_TIMEOUT_SECONDS = 120
# The official addresses, set explicitly so *_BASE_URL variables are ignored.
ANTHROPIC_URL = "https://api.anthropic.com"
OPENAI_URL = "https://api.openai.com/v1"
GEMINI_URL = "https://generativelanguage.googleapis.com/"
_MAX_OUTPUT_TOKENS = 16000

ClientFactory = Callable[[str, float], Any]


@dataclass(frozen=True)
class ApiProvider:
    """What differs between the API backends, also used by `donelog doctor`."""

    backend: Backend
    name: str  # shown to people, e.g. "the OpenAI API"
    key_env: str
    package: str  # the Python module to import
    default_model: str


ANTHROPIC = ApiProvider(
    Backend.ANTHROPIC_API,
    "the Anthropic API",
    "DONELOG_ANTHROPIC_API_KEY",
    "anthropic",
    "claude-opus-5-5",
)
OPENAI = ApiProvider(
    Backend.OPENAI_API,
    "the OpenAI API",
    "DONELOG_OPENAI_API_KEY",
    "openai",
    # OpenAI's model for everyday work; "model" in config.json can choose another.
    "gpt-6.2-sol",
)
GEMINI = ApiProvider(
    Backend.GEMINI_API,
    "the Gemini API",
    "DONELOG_GEMINI_API_KEY",
    "google.genai",
    # Google's Flash model, made for everyday work; "model" can choose another.
    "gemini-3.8-flash",
)
PROVIDERS: dict[Backend, ApiProvider] = {p.backend: p for p in (ANTHROPIC, OPENAI, GEMINI)}
API_KEY_ENVS = tuple(p.key_env for p in PROVIDERS.values())


def read_api_key(provider: ApiProvider) -> str:
    key = os.environ.get(provider.key_env, "").strip()
    if not key:
        raise AskError(f"Set the {provider.key_env} environment variable to use {provider.name}.")
    return key


def parse_json_answer(text: str | None, provider: ApiProvider) -> Mapping[str, Any]:
    if not text:
        raise AskError(f"{_capital(provider.name)} returned no text.")
    try:
        parsed = json.loads(text)
    except ValueError as error:
        raise AskError(f"{_capital(provider.name)} did not return the answer as JSON.") from error
    if not isinstance(parsed, dict):
        raise AskError(f"{_capital(provider.name)} did not return the answer as a JSON object.")
    return parsed


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _missing_package(provider: ApiProvider) -> AskError:
    return AskError(
        f"{_capital(provider.name)} needs the `{provider.package}` package, which comes "
        "with donelog. Reinstall donelog: uv tool install --reinstall donelog "
        "(or, if you installed it with pip: pip install --force-reinstall donelog)"
    )


def _describe_status(provider: ApiProvider, status: int | None) -> str:
    """Explain an HTTP error from any of the APIs in plain words (without the key)."""
    name = provider.name
    if status == 401:
        return f"The API key in {provider.key_env} was rejected. Check that it is correct."
    if status == 403:
        return "This API key is not allowed to use this model."
    if status == 404:
        return 'The model was not found. Check "model" in .donelog/config.json.'
    if status == 429:
        return (
            f"{_capital(name)} is rate limiting requests (or the quota is used up). "
            "Try again later."
        )
    if status is not None:
        return f"{_capital(name)} returned an error (HTTP {status})."
    return f"The request to {name} failed."


class _ApiBackend:
    provider: ApiProvider

    def __init__(
        self,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._model = model or self.provider.default_model
        self._timeout = timeout
        self._client_factory = client_factory

    def _client(self) -> Any:
        api_key = read_api_key(self.provider)
        if self._client_factory is not None:
            return self._client_factory(api_key, self._timeout)
        return self._make_client(api_key)

    def _make_client(self, api_key: str) -> Any:
        raise NotImplementedError


class AnthropicApiBackend(_ApiBackend):
    """Answer with the Anthropic API (Claude). Key: DONELOG_ANTHROPIC_API_KEY."""

    provider = ANTHROPIC

    def _make_client(self, api_key: str) -> Any:
        try:
            import anthropic
        except ImportError as error:
            raise _missing_package(self.provider) from error
        # Pass the key and the address explicitly, so ANTHROPIC_API_KEY and
        # ANTHROPIC_BASE_URL (set for other tools) can never change where it goes.
        return anthropic.Anthropic(
            api_key=api_key, base_url=ANTHROPIC_URL, timeout=self._timeout, max_retries=2
        )

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        client = self._client()
        try:
            response = client.beta.messages.create(
                model=self._model,
                max_tokens=_MAX_OUTPUT_TOKENS,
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
            raise AskError(_describe_anthropic_error(error)) from error

        if getattr(response, "stop_reason", None) == "refusal":
            raise AskError("Claude declined to answer this question.")
        text = next(
            (block.text for block in response.content if getattr(block, "type", "") == "text"),
            None,
        )
        return parse_json_answer(text, self.provider)


def _describe_anthropic_error(error: Exception) -> str:
    try:
        import anthropic
    except ImportError:  # only reachable with a custom client_factory in tests
        return f"The Anthropic API request failed: {type(error).__name__}"
    if isinstance(error, anthropic.APIStatusError):
        return _describe_status(ANTHROPIC, error.status_code)
    if isinstance(error, anthropic.APITimeoutError):
        return "The Anthropic API did not answer in time. Please try again."
    if isinstance(error, anthropic.APIConnectionError):
        return "Could not reach the Anthropic API. Check your internet connection."
    return f"The Anthropic API request failed: {type(error).__name__}"


class OpenAiApiBackend(_ApiBackend):
    """Answer with the OpenAI API (Responses API). Key: DONELOG_OPENAI_API_KEY."""

    provider = OPENAI

    def _make_client(self, api_key: str) -> Any:
        try:
            import openai
        except ImportError as error:
            raise _missing_package(self.provider) from error
        # Explicit key and address, so OPENAI_API_KEY and OPENAI_BASE_URL are never
        # used. OPENAI_ORG_ID / OPENAI_PROJECT_ID would bill another project, so
        # those two headers are left out (Omit removes a header).
        return openai.OpenAI(
            api_key=api_key,
            base_url=OPENAI_URL,
            default_headers={"OpenAI-Organization": openai.Omit(), "OpenAI-Project": openai.Omit()},
            timeout=self._timeout,
            max_retries=2,
        )

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        client = self._client()
        try:
            response = client.responses.create(
                model=self._model,
                instructions=system,
                input=prompt,
                max_output_tokens=_MAX_OUTPUT_TOKENS,
                store=False,  # do not keep the tasks on OpenAI's side
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "answer",
                        "schema": dict(schema),
                        "strict": True,
                    }
                },
            )
        except Exception as error:
            raise AskError(_describe_openai_error(error)) from error

        if _openai_refused(response):
            raise AskError("The OpenAI model declined to answer this question.")
        if getattr(response, "status", None) == "incomplete":
            raise AskError("The OpenAI API stopped before the answer was complete. Try again.")
        return parse_json_answer(getattr(response, "output_text", None), self.provider)


def _openai_refused(response: Any) -> bool:
    for item in getattr(response, "output", None) or []:
        for part in getattr(item, "content", None) or []:
            if getattr(part, "type", "") == "refusal":
                return True
    return False


def _describe_openai_error(error: Exception) -> str:
    try:
        import openai
    except ImportError:  # only reachable with a custom client_factory in tests
        return f"The OpenAI API request failed: {type(error).__name__}"
    if isinstance(error, openai.APIStatusError):
        return _describe_status(OPENAI, error.status_code)
    if isinstance(error, openai.APITimeoutError):
        return "The OpenAI API did not answer in time. Please try again."
    if isinstance(error, openai.APIConnectionError):
        return "Could not reach the OpenAI API. Check your internet connection."
    return f"The OpenAI API request failed: {type(error).__name__}"


class GeminiApiBackend(_ApiBackend):
    """Answer with the Gemini API (Google). Key: DONELOG_GEMINI_API_KEY."""

    provider = GEMINI

    def _make_client(self, api_key: str) -> Any:
        try:
            from google import genai
            from google.genai import types
        except ImportError as error:
            raise _missing_package(self.provider) from error
        # Explicit key, so GEMINI_API_KEY and GOOGLE_API_KEY are never used, and
        # vertexai=False, so GOOGLE_GENAI_USE_VERTEXAI cannot send it to Vertex AI.
        # The SDK takes the timeout in milliseconds.
        options = types.HttpOptions(base_url=GEMINI_URL, timeout=int(self._timeout * 1000))
        return genai.Client(vertexai=False, api_key=api_key, http_options=options)

    def complete(self, system: str, prompt: str, schema: Mapping[str, Any]) -> Mapping[str, Any]:
        client = self._client()
        try:
            response = client.models.generate_content(
                model=self._model,
                contents=prompt,
                config={
                    "system_instruction": system,
                    "max_output_tokens": _MAX_OUTPUT_TOKENS,
                    "response_mime_type": "application/json",
                    "response_json_schema": dict(schema),
                },
            )
        except Exception as error:
            raise AskError(_describe_gemini_error(error)) from error

        feedback = getattr(response, "prompt_feedback", None)
        if feedback is not None and getattr(feedback, "block_reason", None):
            raise AskError("The Gemini model declined to answer this question.")
        finish = _gemini_finish_reason(response)
        if finish in _GEMINI_REFUSALS:
            raise AskError("The Gemini model declined to answer this question.")
        if finish == "MAX_TOKENS":
            raise AskError("The Gemini API stopped before the answer was complete. Try again.")
        return parse_json_answer(getattr(response, "text", None), self.provider)


_GEMINI_REFUSALS = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}


def _gemini_finish_reason(response: Any) -> str:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return ""
    reason = getattr(candidates[0], "finish_reason", None)
    # The SDK gives an enum member; its name is the text Google documents.
    return str(getattr(reason, "name", reason or ""))


def _describe_gemini_error(error: Exception) -> str:
    try:
        from google.genai import errors
    except ImportError:  # only reachable with a custom client_factory in tests
        return f"The Gemini API request failed: {type(error).__name__}"
    if isinstance(error, errors.APIError):
        status = getattr(error, "code", None)
        # Gemini answers 400 (not 401) for a wrong key. This depends on Google's
        # wording; another 400 would only be shown as a generic HTTP error.
        if status == 400 and "API key" in str(getattr(error, "message", "")):
            status = 401
        return _describe_status(GEMINI, status if isinstance(status, int) else None)
    # google-genai sends requests with whichever HTTP library is installed
    # (httpx, httpx2, requests or aiohttp), so look at the error's class names.
    names = {cls.__name__ for cls in type(error).__mro__}
    if names & _TIMEOUT_ERRORS:
        return "The Gemini API did not answer in time. Please try again."
    if names & _CONNECTION_ERRORS:
        return "Could not reach the Gemini API. Check your internet connection."
    return f"The Gemini API request failed: {type(error).__name__}"


_TIMEOUT_ERRORS = {"TimeoutException", "Timeout", "TimeoutError"}
_CONNECTION_ERRORS = {"TransportError", "ConnectError", "ConnectionError", "ClientConnectionError"}


_BACKEND_CLASSES: dict[Backend, type[_ApiBackend]] = {
    Backend.ANTHROPIC_API: AnthropicApiBackend,
    Backend.OPENAI_API: OpenAiApiBackend,
    Backend.GEMINI_API: GeminiApiBackend,
}


def make_api_backend(backend: Backend, model: str | None) -> AskBackend:
    return _BACKEND_CLASSES[backend](model=model)
