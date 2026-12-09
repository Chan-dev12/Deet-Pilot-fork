"""Egress guard (P8, D24): LLM calls may only go to allow-listed local hosts. Fails closed.

Only loopback hosts (``localhost``, ``127.0.0.0/8``, ``::1``) and ``host.docker.internal`` (D24)
can ever be allowed. ``DSP_LLM_ALLOWED_HOSTS`` may narrow that set but never widen it: any other
entry is rejected when the settings load and ignored by ``assert_allowed`` (defence in depth).
HTTP clients for the LLM never read proxy settings from the environment and never follow
redirects, so loopback traffic cannot be routed off the machine (``local_http_client``).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable
from urllib.parse import urlsplit

import httpx

DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {"localhost", "127.0.0.1", "host.docker.internal"}
)

# Host names (not IP literals) that may be allowed. D24 names exactly these two.
_PERMITTED_NAMES: frozenset[str] = frozenset({"localhost", "host.docker.internal"})


class EgressBlocked(ValueError):
    """The LLM endpoint is not an allowed local host."""


def is_permitted_host(host: str) -> bool:
    """True for ``localhost``, ``host.docker.internal`` and loopback IP literals only."""
    name = host.strip().lower().strip("[]")
    if name in _PERMITTED_NAMES:
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def non_local_hosts(hosts: Iterable[str]) -> list[str]:
    """The entries of ``hosts`` that may never be allowed (sorted, lower-cased)."""
    return sorted({h.strip().lower() for h in hosts if h.strip() and not is_permitted_host(h)})


def assert_allowed(base_url: str, allowed_hosts: Iterable[str] | None = None) -> str:
    """Return the lower-cased host of ``base_url`` or raise ``EgressBlocked``."""
    requested = {h.strip().lower().strip("[]") for h in (allowed_hosts or DEFAULT_ALLOWED_HOSTS)}
    # Fail closed: a non-local entry never widens the allowlist, whoever passed it in.
    allowed = {h for h in requested if h and is_permitted_host(h)}
    try:
        parts = urlsplit(base_url.strip())
        host = (parts.hostname or "").lower()
        _ = parts.port  # raises ValueError on a malformed port
    except ValueError as exc:
        raise EgressBlocked(f"invalid LLM base URL: {base_url!r}") from exc
    if parts.scheme not in ("http", "https"):
        raise EgressBlocked(f"LLM base URL scheme must be http or https, got {parts.scheme!r}")
    if parts.username or parts.password:
        raise EgressBlocked("LLM base URL must not contain credentials")
    if not host or host not in allowed or not is_permitted_host(host):
        raise EgressBlocked(
            f"LLM host {host or '(none)'!r} is not in the allowed local hosts "
            f"({', '.join(sorted(allowed)) or 'none'})"
        )
    return host


def local_http_client(
    timeout: float, transport: httpx.BaseTransport | None = None
) -> httpx.Client:
    """An httpx client for the local LLM: no environment proxies, no redirects (P8)."""
    return httpx.Client(
        timeout=timeout, transport=transport, trust_env=False, follow_redirects=False
    )
