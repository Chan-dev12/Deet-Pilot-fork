"""Test-only fakes (P11: fake / replay LLM providers live ONLY under backend/tests/)."""

from tests.fakes.llm import FakeLlmProvider

__all__ = ["FakeLlmProvider"]
