"""Public Pydantic models for wraps-email.

Input params are normalized here (a single address or a list, a bare string or
an EmailAddress) so the client and transport layers work with clean list[str].
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict

SuppressionReason: TypeAlias = Literal["BOUNCE", "COMPLAINT"]


class EmailAddress(BaseModel):
    model_config = ConfigDict(frozen=True)

    email: str
    name: str | None = None

    def format(self) -> str:
        """Render as an RFC 5322 address ("Name <email>" or bare email)."""
        return f"{self.name} <{self.email}>" if self.name else self.email


class Attachment(BaseModel):
    """A file to attach. ``content`` is raw bytes, or a string decoded per
    ``encoding``. ``content_type`` is guessed from ``filename`` when omitted."""

    filename: str
    content: bytes | str
    content_type: str | None = None
    encoding: str = "utf-8"  # how to decode a str `content` ("utf-8" or "base64")


# A recipient field accepts any of these shapes, like the JS SDK.
AddressField: TypeAlias = "str | EmailAddress | list[str | EmailAddress]"


class SendEmailResult(BaseModel):
    message_id: str
    request_id: str


class BatchEntryResult(BaseModel):
    """Outcome of a single message within a batch send."""

    index: int
    success: bool
    message_id: str | None = None
    request_id: str | None = None
    error: str | None = None
    error_code: str | None = None


class SendBatchResult(BaseModel):
    """Result of a batch send. Never raises on partial failure — inspect
    ``results`` (aligned to input order) and the success/failure counts."""

    results: list[BatchEntryResult]
    success_count: int
    failure_count: int


class Template(BaseModel):
    """A SES-stored email template."""

    name: str
    subject: str
    html: str | None = None
    text: str | None = None


class TemplateMetadata(BaseModel):
    """Summary of a stored template, as returned by list()."""

    name: str
    created_at: datetime | None = None


class TemplateListResult(BaseModel):
    templates: list[TemplateMetadata]
    next_token: str | None = None


class SuppressionEntry(BaseModel):
    """An address on the account-level SES suppression list."""

    email: str
    reason: str
    last_update_time: datetime | None = None


class SuppressionListResult(BaseModel):
    entries: list[SuppressionEntry]
    next_token: str | None = None


class SendEmailParams(BaseModel):
    """Validated send() input. ``from_`` maps to the SES FromEmailAddress
    (named ``from_`` because ``from`` is a Python keyword)."""

    from_: str | EmailAddress
    to: str | EmailAddress | list[str | EmailAddress]
    subject: str
    cc: str | EmailAddress | list[str | EmailAddress] | None = None
    bcc: str | EmailAddress | list[str | EmailAddress] | None = None
    reply_to: str | EmailAddress | list[str | EmailAddress] | None = None
    html: str | None = None
    text: str | None = None
    attachments: list[Attachment] | None = None
    configuration_set_name: str | None = None
    tags: dict[str, str] | None = None
