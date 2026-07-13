"""Public Pydantic models for wraps-email.

Input params are normalized here (a single address or a list, a bare string or
an EmailAddress) so the client and transport layers work with clean list[str].
"""

from __future__ import annotations

from typing import TypeAlias

from pydantic import BaseModel, ConfigDict


class EmailAddress(BaseModel):
    model_config = ConfigDict(frozen=True)

    email: str
    name: str | None = None

    def format(self) -> str:
        """Render as an RFC 5322 address ("Name <email>" or bare email)."""
        return f"{self.name} <{self.email}>" if self.name else self.email


# A recipient field accepts any of these shapes, like the JS SDK.
AddressField: TypeAlias = "str | EmailAddress | list[str | EmailAddress]"


class SendEmailResult(BaseModel):
    message_id: str
    request_id: str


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
    configuration_set_name: str | None = None
    tags: dict[str, str] | None = None
