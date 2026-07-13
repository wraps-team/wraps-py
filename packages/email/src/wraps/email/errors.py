"""Error hierarchy for wraps-email.

Mirrors the JS SDK: a base error with typed subclasses carrying structured
fields (code / request_id / retryable / field) so callers can branch on the
failure mode rather than parse strings.
"""

from __future__ import annotations

# Re-exported so callers have a single import site.
from ._transport.credentials import CredentialsError

__all__ = [
    "BatchError",
    "CredentialsError",
    "SESError",
    "ValidationError",
    "WrapsEmailError",
]


class WrapsEmailError(Exception):
    """Base class for all wraps-email errors."""


class ValidationError(WrapsEmailError):
    """Invalid input, caught before any AWS call."""

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class SESError(WrapsEmailError):
    """An AWS SES API call failed."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        request_id: str = "",
        retryable: bool = False,
        status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.request_id = request_id
        self.retryable = retryable
        self.status = status


class BatchError(WrapsEmailError):
    """A batch send partially failed."""

    def __init__(
        self,
        message: str,
        *,
        results: list[object],
        success_count: int,
        failure_count: int,
    ) -> None:
        super().__init__(message)
        self.results = results
        self.success_count = success_count
        self.failure_count = failure_count
