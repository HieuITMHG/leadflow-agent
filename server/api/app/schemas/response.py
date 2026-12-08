from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str = Field(..., examples=["VALIDATION_ERROR", "UNAUTHORIZED", "INTERNAL_ERROR"])
    detail: Any = None


class ResponseMeta(BaseModel):
    correlation_id: str | None = None
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ApiResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str = "Success"
    data: T | None = None
    error: ErrorDetail | None = None
    meta: ResponseMeta = Field(default_factory=ResponseMeta)

    @classmethod
    def ok(
        cls,
        data: T,
        message: str = "Success",
        correlation_id: str | None = None,
    ) -> "ApiResponse[T]":
        return cls(
            success=True,
            message=message,
            data=data,
            error=None,
            meta=ResponseMeta(correlation_id=correlation_id),
        )

    @classmethod
    def fail(
        cls,
        code: str,
        message: str,
        detail: Any = None,
        correlation_id: str | None = None,
    ) -> "ApiResponse[Any]":
        return cls(
            success=False,
            message=message,
            data=None,
            error=ErrorDetail(code=code, detail=detail),
            meta=ResponseMeta(correlation_id=correlation_id),
        )