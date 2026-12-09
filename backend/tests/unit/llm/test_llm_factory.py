from __future__ import annotations

import httpx

from app.llm.factory import get_llm_status, get_provider
from app.llm.ollama import OllamaProvider
from app.settings import Settings


def _settings(**kw) -> Settings:
    base = {"llm_base_url": "http://127.0.0.1:11434", "llm_model": "qwen3:4b",
            "llm_timeout_s": 30.0, "llm_allowed_hosts": "localhost,127.0.0.1,host.docker.internal"}
    base.update(kw)
    return Settings(**base)


def _tags(names: list[str], calls: list[str] | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        return httpx.Response(200, json={"models": [{"name": n} for n in names]})

    return httpx.MockTransport(handler)


def test_no_model_configured_means_no_ai() -> None:
    calls: list[str] = []
    settings = _settings(llm_model="")
    assert get_provider(settings, _tags(["qwen3:4b"], calls)) is None
    assert calls == []  # not even probed
    assert get_llm_status(settings, _tags([])) == {
        "mode": "no_ai", "available": False, "model": None, "label": "Pattern check (no AI)"
    }


def test_available_model() -> None:
    calls: list[str] = []
    provider = get_provider(_settings(), _tags(["llama3:8b", "qwen3:4b"], calls))
    assert isinstance(provider, OllamaProvider) and provider.model == "qwen3:4b"
    assert calls == ["http://127.0.0.1:11434/api/tags"]
    status = get_llm_status(_settings(), _tags(["qwen3:4b"]))
    assert status == {"mode": "ai", "available": True, "model": "qwen3:4b",
                      "label": "Local AI (qwen3:4b)"}


def test_untagged_model_matches_latest() -> None:
    assert get_provider(_settings(llm_model="mistral"), _tags(["mistral:latest"])) is not None


def test_model_not_listed() -> None:
    assert get_provider(_settings(), _tags(["llama3:8b"])) is None


def test_host_not_allowed_never_probed() -> None:
    calls: list[str] = []
    settings = _settings(llm_base_url="https://llm.example.com")
    assert get_provider(settings, _tags(["qwen3:4b"], calls)) is None
    assert calls == []


def test_unreachable_server() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    status = get_llm_status(_settings(), httpx.MockTransport(handler))
    assert status["mode"] == "no_ai" and status["label"] == "Pattern check (no AI)"
    assert status["model"] == "qwen3:4b"


def test_probe_ignores_env_proxies_and_redirects(monkeypatch) -> None:
    built: list[dict] = []

    class Spy(httpx.Client):
        def __init__(self, **kwargs) -> None:
            built.append(kwargs)
            super().__init__(**kwargs)

    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example.com:3128")
    monkeypatch.setattr(httpx, "Client", Spy)
    assert get_provider(_settings(), _tags(["qwen3:4b"])) is not None
    assert built and all(k["trust_env"] is False and k["follow_redirects"] is False for k in built)


def test_probe_redirect_not_followed() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(302, headers={"Location": "https://llm.example.com/api/tags"})

    assert get_provider(_settings(), httpx.MockTransport(handler)) is None
    assert calls == ["http://127.0.0.1:11434/api/tags"]
