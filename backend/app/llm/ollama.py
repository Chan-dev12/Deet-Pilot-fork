"""Ollama provider (local only). Answers are verbatim spans; the engines verify every one of them.

Uses POST {base}/api/chat with stream=false, temperature 0 and ``format`` = the JSON Schema of the
expected answer, so the model is constrained to the answer shape (OQ-16).
"""

from __future__ import annotations

import json
from collections.abc import Iterable

import httpx
from pydantic import ValidationError

from app.engines.types import LlmClauseAnswer, LlmFieldAnswer
from app.llm.egress import assert_allowed, local_http_client

FIELD_SYSTEM_PROMPT = (
    "You locate values in engineering document rows. Each row has an id like r12. "
    "For each requested field that is stated in the rows, return one answer with: field_key; "
    "value_text = the value copied EXACTLY as written (verbatim characters); unit_text = the unit "
    "copied exactly as written next to the value, or null if none is written; quote = a verbatim "
    "substring of that row containing the value; anchor = the row id. "
    "Never compute, convert, round, translate or infer numbers or units. Never combine text from "
    "different rows. If a field is not stated, do not answer it."
)

CLAUSE_SYSTEM_PROMPT = (
    "You classify whether vendor text meets a requirement. Use only the evidence rows given. "
    "classification is one of compliant, deviating, unclear, missing. quote must be copied "
    "verbatim from one evidence row and anchor is that row id. Never compute or convert numbers. "
    "If the evidence is vague, hedged or does not address the requirement, answer unclear; if "
    "there is no evidence, answer missing."
)

FIELD_ANSWER_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field_key": {"type": "string"},
                    "value_text": {"type": "string"},
                    "unit_text": {"type": ["string", "null"]},
                    "quote": {"type": "string"},
                    "anchor": {"type": "string"},
                },
                "required": ["field_key", "value_text", "unit_text", "quote", "anchor"],
            },
        }
    },
    "required": ["answers"],
}

CLAUSE_ANSWER_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "classification": {
            "type": "string",
            "enum": ["compliant", "deviating", "unclear", "missing"],
        },
        "quote": {"type": "string"},
        "anchor": {"type": "string"},
        "rationale": {"type": "string"},
    },
    "required": ["classification", "quote", "anchor", "rationale"],
}


class LlmCallError(RuntimeError):
    """The local LLM could not be reached or returned an unusable response."""


def _rows_block(rows: list[tuple[str, str]]) -> str:
    return "\n".join(f"{anchor}: {text}" for anchor, text in rows)


class OllamaProvider:
    """Implements ``app.engines.types.LlmProvider`` against a local Ollama server."""

    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float,
        allowed_hosts: Iterable[str] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._allowed = list(allowed_hosts) if allowed_hosts is not None else None
        assert_allowed(base_url, self._allowed)
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._transport = transport

    def _chat(self, system: str, user: str, schema: dict) -> dict:
        assert_allowed(self.base_url, self._allowed)
        payload = {
            "model": self.model,
            "stream": False,
            "format": schema,
            "options": {"temperature": 0},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            with local_http_client(self.timeout, self._transport) as client:
                response = client.post(f"{self.base_url}/api/chat", json=payload)
                response.raise_for_status()
                content = response.json()["message"]["content"]
            data = json.loads(content)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise LlmCallError(f"local LLM call failed: {type(exc).__name__}") from exc
        if not isinstance(data, dict):
            raise LlmCallError("local LLM returned a non-object JSON answer")
        return data

    def extract_fields(
        self, rows: list[tuple[str, str]], fields: list[dict]
    ) -> list[LlmFieldAnswer]:
        user = (
            "Fields (key, name, label synonyms, value type, unit set):\n"
            + json.dumps(fields, ensure_ascii=False)
            + "\n\nRows:\n"
            + _rows_block(rows)
        )
        data = self._chat(FIELD_SYSTEM_PROMPT, user, FIELD_ANSWER_SCHEMA)
        answers: list[LlmFieldAnswer] = []
        for item in data.get("answers") or []:
            try:
                answers.append(LlmFieldAnswer.model_validate(item))
            except ValidationError:
                continue  # malformed item: dropped (the engine only sees well-formed answers)
        return answers

    def classify_clause(
        self, requirement: str, evidence_rows: list[tuple[str, str]]
    ) -> LlmClauseAnswer | None:
        if not evidence_rows:
            return None
        user = f"Requirement: {requirement}\n\nEvidence rows:\n{_rows_block(evidence_rows)}"
        data = self._chat(CLAUSE_SYSTEM_PROMPT, user, CLAUSE_ANSWER_SCHEMA)
        try:
            return LlmClauseAnswer.model_validate(data)
        except ValidationError:
            return None
