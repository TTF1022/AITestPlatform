"""Project-scoped test case codes such as TC-0001."""

from __future__ import annotations

import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.functional.testcase import TestCase
from app.user_messages import TEST_CASE_CODE_EXISTS, TEST_CASE_CODE_REQUIRED

_TC_NUMBER = re.compile(r"^TC-(\d+)$", re.IGNORECASE)


def clean_case_code(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def format_case_code(number: int) -> str:
    return f"TC-{number:04d}"


def allocate_case_codes(db: Session, project_id: int, count: int) -> list[str]:
    """Next `count` codes after the highest TC- number already used in the project."""
    if count <= 0:
        return []
    rows = (
        db.query(TestCase.case_code)
        .filter(TestCase.project_id == project_id)
        .all()
    )
    highest = 0
    for (raw,) in rows:
        match = _TC_NUMBER.match((raw or "").strip())
        if match:
            highest = max(highest, int(match.group(1)))
    return [format_case_code(highest + offset) for offset in range(1, count + 1)]


def assert_case_code_available(
    db: Session,
    project_id: int,
    code: str,
    *,
    exclude_id: int | None = None,
) -> str:
    cleaned = clean_case_code(code)
    if not cleaned:
        raise AppError("bad_request", TEST_CASE_CODE_REQUIRED, status_code=400)
    taken = db.query(TestCase.id).filter(
        TestCase.project_id == project_id,
        func.lower(TestCase.case_code) == cleaned.casefold(),
    )
    if exclude_id is not None:
        taken = taken.filter(TestCase.id != exclude_id)
    if taken.first() is not None:
        raise AppError("bad_request", TEST_CASE_CODE_EXISTS, status_code=400)
    return cleaned
