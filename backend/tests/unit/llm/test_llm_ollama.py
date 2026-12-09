"""OllamaProvider against httpx.MockTransport (never the network)."""

from __future__ import annotations

import json

import httpx
import pytest

from app.llm.egress import EgressBlocked
from app.llm.ollama import LlmCallError, OllamaProvider


def _transport(content: object, seen: list[dict], status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({"url": str(request.url), "body": json.loads(request.content)})
        body = {"message": {"role": "assistant", "content": json.dumps(content)}}
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


def test_extract_fields_request_and_parse() -> None:
    seen: list[dict] = []
    answers = {"answers": [
        {"field_key": "rated_flow", "value_text": "120", "unit_text": "m3/h",
         "quote": "Rated flow 120 m3/h", "anchor": "r1"},
        {"field_key": "broken"},  # malformed item: dropped
    ]}
    provider = OllamaProvider("http://127.0.0.1:11434", "qwen3:4b", 5,
                              transport=_transport(answers, seen))
    out = provider.extract_fields([("r1", "Rated flow 120 m3/h")],
                                  [{"key": "rated_flow", "name": "Rated flow", "labels": [],
                                    "value_type": "quantity", "unit_set": "FLOW"}])
    assert [a.field_key for a in out] == ["rated_flow"]
    body = seen[0]["body"]
    assert seen[0]["url"] == "http://127.0.0.1:11434/api/chat"
    assert body["stream"] is False and body["options"] == {"temperature": 0}
    assert body["model"] == "qwen3:4b"
    assert body["format"]["properties"]["answers"]["type"] == "array"
    assert "Never compute, convert" in body["messages"][0]["content"]
    assert "r1: Rated flow 120 m3/h" in body["messages"][1]["content"]


def test_classify_clause() -> None:
    seen: list[dict] = []
    answer = {"classification": "unclear", "quote": "Plan 53A or equivalent", "anchor": "r0",
              "rationale": "hedged"}
    provider = OllamaProvider("http://localhost:11434", "m", 5, transport=_transport(answer, seen))
    result = provider.classify_clause("Seal plan 53B", [("r0", "Plan 53A or equivalent")])
    assert result is not None and result.classification == "unclear"
    assert provider.classify_clause("x", []) is None


def test_invalid_clause_answer_is_none() -> None:
    provider = OllamaProvider("http://localhost:11434", "m", 5,
                              transport=_transport({"classification": "maybe"}, []))
    assert provider.classify_clause("x", [("r0", "y")]) is None


def test_http_error_and_bad_json_raise() -> None:
    provider = OllamaProvider("http://localhost:11434", "m", 5,
                              transport=_transport({}, [], status=500))
    with pytest.raises(LlmCallError):
        provider.extract_fields([("r0", "x")], [])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "not json"}})

    provider = OllamaProvider("http://localhost:11434", "m", 5,
                              transport=httpx.MockTransport(handler))
    with pytest.raises(LlmCallError):
        provider.extract_fields([("r0", "x")], [])


def test_remote_host_refused_at_construction() -> None:
    with pytest.raises(EgressBlocked):
        OllamaProvider("https://api.example.com", "m", 5)


class _SpyClient(httpx.Client):
    """Records the keyword arguments every LLM HTTP client is built with."""

    built: list[dict] = []

    def __init__(self, **kwargs) -> None:
        _SpyClient.built.append(kwargs)
        super().__init__(**kwargs)


def test_chat_client_ignores_env_proxies_and_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example.com:3128")
    monkeypatch.setenv("ALL_PROXY", "http://proxy.example.com:3128")
    _SpyClient.built = []
    monkeypatch.setattr(httpx, "Client", _SpyClient)
    answer = {"classification": "unclear", "quote": "y", "anchor": "r0", "rationale": "r"}
    provider = OllamaProvider("http://127.0.0.1:11434", "m", 5, transport=_transport(answer, []))
    provider.classify_clause("x", [("r0", "y")])
    assert len(_SpyClient.built) == 1
    assert _SpyClient.built[0]["trust_env"] is False
    assert _SpyClient.built[0]["follow_redirects"] is False


def test_redirect_is_not_followed() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(307, headers={"Location": "https://llm.example.com/api/chat"})

    provider = OllamaProvider("http://127.0.0.1:11434", "m", 5,
                              transport=httpx.MockTransport(handler))
    with pytest.raises(LlmCallError):
        provider.classify_clause("x", [("r0", "document text")])
    assert seen == ["http://127.0.0.1:11434/api/chat"]
