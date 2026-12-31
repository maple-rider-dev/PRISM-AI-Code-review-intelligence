"""Stands in for a language model in tests."""

import json
from typing import Any

from prism.ai.provider import ModelUnavailableError


def claim(line: int, code: str, **changes: Any) -> dict[str, Any]:
    return {
        "start_line": line,
        "end_line": line + code.count("\n"),
        "code": code,
        "category": "bug",
        "severity": "medium",
        "title": "Wrong total",
        "explanation": "The total is wrong for empty orders.",
        "suggestion": "Handle empty orders.",
        **changes,
    }


class FakeModel:
    """Answers with the given claims, or raw text, or no findings."""

    name = "fake-model"

    def __init__(self, *claims: dict[str, Any], raw: str | None = None, down: bool = False) -> None:
        self.answer = json.dumps({"findings": claims}) if raw is None else raw
        self.down = down
        self.prompts: list[tuple[str, str]] = []

    async def complete(self, system: str, user: str, schema: dict[str, Any]) -> str:
        self.prompts.append((system, user))
        if self.down:
            raise ModelUnavailableError
        return self.answer
