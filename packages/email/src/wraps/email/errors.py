"""Error hierarchy for wraps-email.

Mirrors the JS SDK: a base error with typed subclasses carrying structured
fields (code / request_id / retryable / field) so callers can branch on the
failure mode rather than parse strings. Every error raised by this package
derives from :class:`WrapsEmailError`, so a single ``except WrapsEmailError``
covers all of them.
"""

from __future__ import annotations

__all__ = [
    "CredentialsError",
    "SESError",
    "SandboxError",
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


class CredentialsError(WrapsEmailError):
    """No usable AWS credentials could be resolved.

    The message intentionally does not rank or prescribe an auth method — it
    lists every option equally (SSO, access keys, env vars, AWS_PROFILE).
    """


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


class SandboxError(SESError):
    """SES refused the send because the address is not verified.

    Raised in place of a bare :class:`SESError` when the rejection is the
    sandbox / unverified-identity case, which is the most common first-send
    failure. The message names both causes (wrong region, SES sandbox) and the
    ranked ways out, including the mailbox simulator. ``original_message`` is
    the untouched AWS text.

    Subclasses :class:`SESError`, so existing ``except SESError`` handlers keep
    working unchanged.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str,
        original_message: str,
        request_id: str = "",
        retryable: bool = False,
        status: int | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            request_id=request_id,
            retryable=retryable,
            status=status,
        )
        self.original_message = original_message
