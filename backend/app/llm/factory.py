"""Provider factory and AI status for the UI (honest labels, P11)."""

from __future__ import annotations

from typing import Literal, TypedDict

import httpx

from app.llm.egress import EgressBlocked, assert_allowed, local_http_client
from app.llm.ollama import OllamaProvider
from app.settings import Settings

PROBE_TIMEOUT_S = 1.5
NO_AI_LABEL = "Pattern check (no AI)"


class LlmStatus(TypedDict):
    mode: Literal["ai", "no_ai"]
    available: bool
    model: str | None
    label: str


def _model_listed(model: str, names: list[str]) -> bool:
    wanted = model.strip()
    candidates = {wanted} if ":" in wanted else {wanted, f"{wanted}:latest"}
    return any(name in candidates for name in names)


def _server_has_model(settings: Settings, transport: httpx.BaseTransport | None) -> bool:
    try:
        with local_http_client(PROBE_TIMEOUT_S, transport) as client:
            response = client.get(f"{settings.llm_base_url.rstrip('/')}/api/tags")
            response.raise_for_status()
            models = response.json().get("models") or []
    except (httpx.HTTPError, ValueError, AttributeError):
        return False
    names = [m.get("name") or m.get("model") or "" for m in models if isinstance(m, dict)]
    return _model_listed(settings.llm_model, names)


def get_provider(
    settings: Settings, transport: httpx.BaseTransport | None = None
) -> OllamaProvider | None:
    """A provider only when a model is configured, the host is allowed, the server answers and the
    model is installed. Otherwise None (the labelled no-AI pattern fallback is used)."""
    if not settings.llm_model.strip():
        return None
    try:
        assert_allowed(settings.llm_base_url, settings.allowed_llm_hosts)
    except EgressBlocked:
        return None
    if not _server_has_model(settings, transport):
        return None
    return OllamaProvider(
        settings.llm_base_url, settings.llm_model.strip(), settings.llm_timeout_s,
        allowed_hosts=settings.allowed_llm_hosts, transport=transport,
    )


def get_llm_status(settings: Settings, transport: httpx.BaseTransport | None = None) -> LlmStatus:
    provider = get_provider(settings, transport)
    model = settings.llm_model.strip() or None
    if provider is None:
        return {"mode": "no_ai", "available": False, "model": model, "label": NO_AI_LABEL}
    return {"mode": "ai", "available": True, "model": model, "label": f"Local AI ({model})"}
