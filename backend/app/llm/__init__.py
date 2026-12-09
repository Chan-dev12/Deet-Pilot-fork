"""Local LLM access (Ollama). Owner: build agent A1.

Egress is restricted to DSP_LLM_ALLOWED_HOSTS.
"""

from app.llm.egress import DEFAULT_ALLOWED_HOSTS, EgressBlocked, assert_allowed
from app.llm.factory import NO_AI_LABEL, LlmStatus, get_llm_status, get_provider
from app.llm.ollama import LlmCallError, OllamaProvider

__all__ = [
    "DEFAULT_ALLOWED_HOSTS",
    "NO_AI_LABEL",
    "EgressBlocked",
    "LlmCallError",
    "LlmStatus",
    "OllamaProvider",
    "assert_allowed",
    "get_llm_status",
    "get_provider",
]
