from typing import Any

from pydantic import BaseModel


class ValidationIssue(BaseModel):
    loc: list[str | int]
    msg: str


class ErrorResponse(BaseModel):
    detail: str
    code: str = "bad_request"


class ValidationErrorResponse(ErrorResponse):
    errors: list[ValidationIssue]


RATE_LIMITED_RESPONSES: dict[int | str, dict[str, Any]] = {
    429: {
        "model": ErrorResponse,
        "description": "Too many requests for this action. Retry after the rate-limit window.",
    },
}
