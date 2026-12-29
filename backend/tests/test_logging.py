import json
import logging
import sys

import pytest

from prism.core.logging import REDACTED, JsonFormatter, redact_text


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("token ghp_" + "a" * 36, "a" * 36),
        ("token github_pat_" + "b" * 40, "b" * 40),
        ("key sk-" + "c" * 30, "c" * 30),
        ("Authorization: Bearer abc.def.ghi", "abc.def.ghi"),
        ("postgresql+asyncpg://prism:hunter2@localhost/prism", "hunter2"),
    ],
)
def test_redacts_credentials_in_text(text: str, secret: str) -> None:
    redacted = redact_text(text)
    assert secret not in redacted
    assert REDACTED in redacted


def test_leaves_ordinary_text_alone() -> None:
    text = "GET http://localhost:8000/api/health took 3 ms"
    assert redact_text(text) == text


def test_redacts_nested_fields_by_name() -> None:
    record = logging.makeLogRecord(
        {"msg": "x", "data": {"access_token": "abc", "repo": "demo"}, "password": "p", "count": 3}
    )
    entry = json.loads(JsonFormatter().format(record))
    assert entry["data"] == {"access_token": REDACTED, "repo": "demo"}
    assert entry["password"] == REDACTED
    assert entry["count"] == 3


def test_redacts_exceptions() -> None:
    try:
        raise ValueError("failed for postgres://u:hunter2@host/db")
    except ValueError:
        record = logging.makeLogRecord({"msg": "x", "exc_info": sys.exc_info()})
    assert "hunter2" not in JsonFormatter().format(record)
