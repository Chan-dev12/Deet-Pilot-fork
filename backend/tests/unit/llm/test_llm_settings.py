"""DSP_LLM_ALLOWED_HOSTS can only narrow the local host set (P8, D24)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.settings import Settings


def test_default_hosts_are_the_d24_set() -> None:
    settings = Settings(llm_allowed_hosts="localhost,127.0.0.1,host.docker.internal")
    assert settings.allowed_llm_hosts == {"localhost", "127.0.0.1", "host.docker.internal"}
    assert Settings.model_fields["llm_allowed_hosts"].default == settings.llm_allowed_hosts


def test_narrower_local_list_is_accepted() -> None:
    settings = Settings(llm_allowed_hosts=" LOCALHOST , [::1], 127.0.0.2 ")
    assert settings.allowed_llm_hosts == {"localhost", "::1", "127.0.0.2"}


@pytest.mark.parametrize(
    "value",
    ["gpu.example.com", "localhost,10.0.0.5", "127.0.0.1,api.example.com,host.docker.internal",
     "0.0.0.0", "localhost.evil.com"],
)
def test_non_local_host_rejected_at_load(value: str) -> None:
    with pytest.raises(ValidationError, match="DSP_LLM_ALLOWED_HOSTS may only list"):
        Settings(llm_allowed_hosts=value)


def test_non_local_host_rejected_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DSP_LLM_ALLOWED_HOSTS", "localhost,gpu.example.com")
    with pytest.raises(ValidationError) as info:
        Settings()
    message = str(info.value)
    assert "gpu.example.com" in message and "SSH tunnel" in message
