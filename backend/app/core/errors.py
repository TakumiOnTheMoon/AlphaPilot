"""Application error hierarchy and safe error responses."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ApiError(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class AppError(Exception):
    """Base application error with a stable error code."""

    code: str = "internal_error"
    status_code: int = 500

    def __init__(self, message: str, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code


class NotFoundError(AppError):
    code = "not_found"
    status_code = 404


class ValidationError(AppError):
    code = "validation_error"
    status_code = 422


class ProviderError(AppError):
    code = "provider_error"
    status_code = 502


class ProviderTimeoutError(ProviderError):
    code = "provider_timeout"


class ProviderRateLimitedError(ProviderError):
    code = "provider_rate_limited"
    status_code = 429


class ProviderAccessDeniedError(ProviderError):
    code = "provider_access_denied"
    status_code = 403
