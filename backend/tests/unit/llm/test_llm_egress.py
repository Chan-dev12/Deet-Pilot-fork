from __future__ import annotations

import httpx
import pytest

from app.llm.egress import (
    EgressBlocked,
    assert_allowed,
    is_permitted_host,
    local_http_client,
    non_local_hosts,
)


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:11434", "http://localhost:11434/", "https://LOCALHOST",
     "http://host.docker.internal:11434"],
)
def test_local_hosts_allowed(url: str) -> None:
    assert assert_allowed(url) in {"127.0.0.1", "localhost", "host.docker.internal"}


@pytest.mark.parametrize(
    "url",
    ["https://api.example.com", "http://10.0.0.5:11434", "ftp://localhost", "file:///etc/passwd",
     "http://user:pw@localhost:11434", "localhost:11434", "http://localhost.evil.com",
     "http://localhost:notaport"],
)
def test_other_hosts_blocked(url: str) -> None:
    with pytest.raises(EgressBlocked):
        assert_allowed(url)


def test_custom_allowlist_can_only_narrow() -> None:
    # A custom list narrows the local set ...
    assert assert_allowed("http://localhost:11434", {"localhost"}) == "localhost"
    with pytest.raises(EgressBlocked):
        assert_allowed("http://127.0.0.1:11434", {"localhost"})
    # ... and can never widen it: non-local entries are ignored, so the call fails closed (P8, D24).
    for host, url in [("gpu-tunnel", "http://gpu-tunnel:11434"),
                      ("10.0.0.5", "http://10.0.0.5:11434"),
                      ("api.example.com", "https://api.example.com")]:
        with pytest.raises(EgressBlocked):
            assert_allowed(url, {host})
    with pytest.raises(EgressBlocked):
        assert_allowed("http://127.0.0.1:11434", {"gpu-tunnel"})


@pytest.mark.parametrize(
    ("url", "allowed", "host"),
    [("http://[::1]:11434", {"::1"}, "::1"),
     ("http://[::1]:11434", {"[::1]"}, "::1"),
     ("http://127.0.0.2:11434", {"127.0.0.2"}, "127.0.0.2")],
)
def test_other_loopback_addresses_can_be_allowed(url: str, allowed: set[str], host: str) -> None:
    assert assert_allowed(url, allowed) == host


@pytest.mark.parametrize(
    "host",
    ["localhost", "LOCALHOST", "127.0.0.1", "127.255.0.9", "::1", "[::1]", "host.docker.internal"],
)
def test_permitted_hosts(host: str) -> None:
    assert is_permitted_host(host)


@pytest.mark.parametrize(
    "host",
    ["gpu-tunnel", "10.0.0.5", "192.168.1.2", "0.0.0.0", "::", "localhost.evil.com",
     "api.example.com", "127.1", ""],
)
def test_not_permitted_hosts(host: str) -> None:
    assert not is_permitted_host(host)


def test_non_local_hosts_lists_only_the_offenders() -> None:
    assert non_local_hosts(["localhost", " GPU.example.com ", "", "::1", "10.0.0.5"]) == [
        "10.0.0.5", "gpu.example.com"
    ]


_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def test_local_client_ignores_environment_proxies(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in _PROXY_VARS:
        monkeypatch.setenv(var, "http://proxy.example.com:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    # Control: a default httpx client would route loopback LLM traffic through the proxy.
    with httpx.Client() as default_client:
        assert default_client._mounts, "test setup: env proxy not picked up by httpx"
    with local_http_client(5.0) as client:
        assert client.trust_env is False
        assert client.follow_redirects is False
        assert not client._mounts  # no proxy transport mounted for any URL pattern
        transport = client._transport_for_url(httpx.URL("http://127.0.0.1:11434/api/chat"))
        assert transport is client._transport
        assert getattr(transport._pool, "_proxy_url", None) is None
        assert type(transport._pool).__name__ == "ConnectionPool"
