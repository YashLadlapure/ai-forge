import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.orchestration.providers import (
    DemoProvider,
    GenerateRequest,
    OllamaProvider,
    OpenAIProvider,
    ProviderError,
    build_providers,
)

REQ = GenerateRequest(
    "m", "system", "user", {"type": "object", "properties": {"a": {"type": "string"}}}
)


def _response(status: int, body: dict[str, object]) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("POST", "http://x"))


def test_openai_parses_reply_and_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def post(url: str, **kw: object) -> httpx.Response:
        seen.update(url=url, **kw)
        return _response(
            200,
            {
                "model": "gpt-x-2026",
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 3},
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    p = OpenAIProvider(Settings(openai_api_key=SecretStr("sk-test-123")))
    r = p.generate(REQ)
    assert (r.text, r.tokens_in, r.tokens_out, r.model_version) == ("{}", 7, 3, "gpt-x-2026")
    assert str(seen["url"]).endswith("/chat/completions")
    assert seen["headers"] == {"Authorization": "Bearer sk-test-123"}


def test_openai_without_key_is_a_permanent_error_and_reports_unconfigured() -> None:
    p = OpenAIProvider(Settings(openai_api_key=None))
    assert p.status().configured is False
    with pytest.raises(ProviderError) as e:
        p.generate(REQ)
    assert e.value.transient is False


@pytest.mark.parametrize(
    ("code", "transient"), [(429, True), (503, True), (400, False), (401, False)]
)
def test_http_errors_are_classified_and_never_leak_the_body(
    monkeypatch: pytest.MonkeyPatch, code: int, transient: bool
) -> None:
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _response(code, {"error": "SECRET-BODY"}))
    p = OpenAIProvider(Settings(openai_api_key=SecretStr("sk-test-123")))
    with pytest.raises(ProviderError) as e:
        p.generate(REQ)
    assert e.value.transient is transient
    assert "SECRET-BODY" not in str(e.value) and "sk-test" not in str(e.value)


def test_timeouts_and_connection_errors_are_transient(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> httpx.Response:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(ProviderError) as e:
        OllamaProvider(Settings()).generate(REQ)
    assert e.value.transient is True


def test_ollama_sends_the_schema_and_parses_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def post(url: str, **kw: object) -> httpx.Response:
        seen.update(kw)
        return _response(
            200, {"message": {"content": "{}"}, "prompt_eval_count": 5, "eval_count": 9}
        )

    monkeypatch.setattr(httpx, "post", post)
    r = OllamaProvider(Settings()).generate(REQ)
    assert (r.tokens_in, r.tokens_out) == (5, 9)
    assert seen["json"]["format"] == REQ.json_schema  # type: ignore[index]
    assert seen["json"]["stream"] is False  # type: ignore[index]


def test_ollama_status_when_server_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: object, **k: object) -> httpx.Response:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", boom)
    st = OllamaProvider(Settings()).status()
    assert st.available is False and st.models == []


def test_demo_provider_is_never_built_in_production() -> None:
    prod = Settings(
        env="production",
        jwt_secret="x" * 40,
        embedding_provider="openai",
        credential_encryption_key="k" * 40,  # type: ignore[arg-type]
    )
    assert "demo" not in build_providers(prod)
    assert "demo" in build_providers(Settings(env="development"))
    assert DemoProvider().status().available is True
