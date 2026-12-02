"""Common provider interface and the OpenAI, Ollama and offline demo providers.

Providers are synchronous: agent runs execute in a worker thread, never on the request path.
Errors are split into transient (worth retrying or falling back) and permanent.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings


class ProviderError(Exception):
    def __init__(self, message: str, *, transient: bool) -> None:
        super().__init__(message)
        self.transient = transient


@dataclass
class GenerateRequest:
    model: str
    system: str
    user: str
    json_schema: dict[str, Any]
    temperature: float = 0.2
    max_tokens: int = 4096


@dataclass
class GenerateResult:
    text: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    model_version: str | None = None


@dataclass
class ProviderStatus:
    name: str
    configured: bool
    available: bool
    detail: str = ""
    models: list[str] = field(default_factory=list)


class LLMProvider(Protocol):
    name: str

    def status(self) -> ProviderStatus: ...

    def generate(self, req: GenerateRequest) -> GenerateResult: ...


def _http_error(provider: str, exc: Exception) -> ProviderError:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        # Never echo the response body: it can contain request content.
        return ProviderError(
            f"{provider} returned HTTP {code}", transient=code in (408, 429) or code >= 500
        )
    if isinstance(exc, httpx.TimeoutException):
        return ProviderError(f"{provider} timed out", transient=True)
    return ProviderError(f"{provider} is unreachable", transient=True)


class OpenAIProvider:
    name = "openai"
    _key_required = True
    _token_param = "max_completion_tokens"  # noqa: S105 - request field name, not a secret

    def __init__(self, settings: Settings) -> None:
        self._key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        self._base = settings.openai_base_url.rstrip("/")
        self._timeout = settings.ai_timeout_seconds

    def status(self) -> ProviderStatus:
        if not self._key:
            return ProviderStatus(self.name, False, False, "AIFORGE_OPENAI_API_KEY is not set")
        return ProviderStatus(self.name, True, True, "API key configured (not verified)")

    def generate(self, req: GenerateRequest) -> GenerateResult:
        if self._key_required and not self._key:
            raise ProviderError(f"{self.name} API key is not configured", transient=False)
        body = {
            "model": req.model,
            "temperature": req.temperature,
            self._token_param: req.max_tokens,
            "messages": [
                {"role": "system", "content": req.system},
                {"role": "user", "content": req.user},
            ],
            "response_format": {"type": "json_object"},
        }
        try:
            r = httpx.post(
                f"{self._base}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {self._key}"} if self._key else {},
                timeout=self._timeout,
            )
            r.raise_for_status()
            data = r.json()
            usage = data.get("usage") or {}
            return GenerateResult(
                text=data["choices"][0]["message"]["content"] or "",
                tokens_in=usage.get("prompt_tokens"),
                tokens_out=usage.get("completion_tokens"),
                model_version=data.get("model"),
            )
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise (
                _http_error(self.name, exc)
                if isinstance(exc, httpx.HTTPError)
                else ProviderError(f"{self.name} returned an unexpected response", transient=False)
            ) from None


class CustomProvider(OpenAIProvider):
    """Your own fine-tuned model behind any OpenAI-compatible server (vLLM, llama.cpp, Ollama)."""

    name = "custom"
    _key_required = False
    _token_param = "max_tokens"  # noqa: S105 - request field name, not a secret

    def __init__(self, settings: Settings) -> None:
        key = settings.custom_llm_api_key
        self._key = key.get_secret_value() if key else None
        self._base = settings.custom_llm_base_url.rstrip("/")
        self._timeout = settings.ai_timeout_seconds

    def status(self) -> ProviderStatus:
        if not self._base:
            return ProviderStatus(self.name, False, False, "AIFORGE_CUSTOM_LLM_BASE_URL is not set")
        try:
            r = httpx.get(f"{self._base}/models", timeout=3.0)
            r.raise_for_status()
            names = [m["id"] for m in r.json().get("data", [])]
            return ProviderStatus(self.name, True, True, "Reachable", names)
        except (httpx.HTTPError, KeyError, ValueError):
            return ProviderStatus(self.name, True, False, "The inference server did not answer")

    def generate(self, req: GenerateRequest) -> GenerateResult:
        if not self._base:
            raise ProviderError("The custom model server is not configured", transient=False)
        return super().generate(req)


class OllamaProvider:
    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self._base = settings.ollama_base_url.rstrip("/")
        self._timeout = settings.ai_timeout_seconds

    def status(self) -> ProviderStatus:
        try:
            r = httpx.get(f"{self._base}/api/tags", timeout=3.0)
            r.raise_for_status()
            names = [m["name"] for m in r.json().get("models", [])]
            return ProviderStatus(self.name, True, True, "Reachable", names)
        except (httpx.HTTPError, KeyError, ValueError):
            return ProviderStatus(self.name, True, False, f"No Ollama server at {self._base}")

    def generate(self, req: GenerateRequest) -> GenerateResult:
        body = {
            "model": req.model,
            "stream": False,
            "format": req.json_schema,  # constrained structured output
            "options": {"temperature": req.temperature, "num_predict": req.max_tokens},
            "messages": [
                {"role": "system", "content": req.system},
                {"role": "user", "content": req.user},
            ],
        }
        try:
            r = httpx.post(f"{self._base}/api/chat", json=body, timeout=self._timeout)
            r.raise_for_status()
            data = r.json()
            return GenerateResult(
                text=data["message"]["content"],
                tokens_in=data.get("prompt_eval_count"),
                tokens_out=data.get("eval_count"),
                model_version=data.get("model"),
            )
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise (
                _http_error(self.name, exc)
                if isinstance(exc, httpx.HTTPError)
                else ProviderError("Ollama returned an unexpected response", transient=False)
            ) from None


def _placeholder(schema: dict[str, Any], root: dict[str, Any], key: str = "") -> Any:
    if "$ref" in schema:
        return _placeholder(root["$defs"][schema["$ref"].split("/")[-1]], root, key)
    if "anyOf" in schema:
        options = [o for o in schema["anyOf"] if o.get("type") != "null"]
        return _placeholder(options[0], root, key) if options else None
    kind = schema.get("type")
    if kind == "object":
        return {k: _placeholder(v, root, k) for k, v in schema.get("properties", {}).items()}
    if kind == "array":
        return [_placeholder(schema.get("items", {}), root, key)]
    if kind == "integer":
        return 3
    if kind == "number":
        return 3.0
    if kind == "boolean":
        return False
    if "enum" in schema:
        return schema["enum"][0]
    pattern = schema.get("pattern")
    if isinstance(pattern, str) and pattern.startswith("^(") and pattern.endswith(")$"):
        return pattern[2:-2].split("|")[0]  # the schemas only use "^(a|b|c)$" alternations
    return f"Example {key.replace('_', ' ') or 'text'} (offline demo model, not real analysis)"


class DemoProvider:
    """Returns a schema-valid template. Lets the whole pipeline run with no key and no GPU."""

    name = "demo"

    def status(self) -> ProviderStatus:
        return ProviderStatus(self.name, True, True, "Offline demo model: template output only")

    def generate(self, req: GenerateRequest) -> GenerateResult:
        text = json.dumps(_placeholder(req.json_schema, req.json_schema))
        return GenerateResult(text=text, tokens_in=0, tokens_out=0, model_version="demo-1")


def build_providers(settings: Settings) -> dict[str, LLMProvider]:
    providers: dict[str, LLMProvider] = {
        "openai": OpenAIProvider(settings),
        "ollama": OllamaProvider(settings),
        "custom": CustomProvider(settings),
    }
    if settings.enable_demo_provider and settings.env != "production":
        providers["demo"] = DemoProvider()
    return providers
