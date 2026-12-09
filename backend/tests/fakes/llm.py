"""FakeLlmProvider: a scripted ``LlmProvider`` for tests. Never used by product code.

Answers are given in the constructor, so every test states exactly what "the model" says:

    FakeLlmProvider(field_answers=[LlmFieldAnswer(field_key="rated_flow", value_text="115",
                                                  unit_text="m³/h", quote="...", anchor="r3")])
    FakeLlmProvider(clause_answers={"Plan 53B": LlmClauseAnswer(...)})   # by requirement substring
    FakeLlmProvider(clause_answers=LlmClauseAnswer(...))                 # same answer every call
    FakeLlmProvider(error=RuntimeError("down"))                          # every call raises
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.engines.types import LlmClauseAnswer, LlmFieldAnswer


class FakeLlmProvider:
    def __init__(
        self,
        field_answers: Sequence[LlmFieldAnswer] = (),
        clause_answers: Mapping[str, LlmClauseAnswer | None] | LlmClauseAnswer | None = None,
        *,
        only_requested_fields: bool = False,
        error: Exception | None = None,
        name: str = "fake",
        model: str = "fake",
    ) -> None:
        self.name = name
        self.model = model
        self._field_answers = list(field_answers)
        self._clause_answers = clause_answers
        self._only_requested = only_requested_fields
        self._error = error
        self.field_calls: list[tuple[list[tuple[str, str]], list[dict]]] = []
        self.clause_calls: list[tuple[str, list[tuple[str, str]]]] = []

    def extract_fields(
        self, rows: list[tuple[str, str]], fields: list[dict]
    ) -> list[LlmFieldAnswer]:
        self.field_calls.append((list(rows), list(fields)))
        if self._error is not None:
            raise self._error
        if not self._only_requested:
            return list(self._field_answers)
        requested = {f["key"] for f in fields}
        return [a for a in self._field_answers if a.field_key in requested]

    def classify_clause(
        self, requirement: str, evidence_rows: list[tuple[str, str]]
    ) -> LlmClauseAnswer | None:
        self.clause_calls.append((requirement, list(evidence_rows)))
        if self._error is not None:
            raise self._error
        answers = self._clause_answers
        if answers is None or isinstance(answers, LlmClauseAnswer):
            return answers
        if requirement in answers:
            return answers[requirement]
        for key, answer in answers.items():
            if key in requirement:
                return answer
        return None
