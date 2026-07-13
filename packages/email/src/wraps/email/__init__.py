"""wraps-email — send email via AWS SES from Python."""

from __future__ import annotations

from .client import WrapsEmail
from .errors import (
    BatchError,
    CredentialsError,
    SESError,
    ValidationError,
    WrapsEmailError,
)
from .models import (
    Attachment,
    BatchEntryResult,
    EmailAddress,
    SendBatchResult,
    SendEmailParams,
    SendEmailResult,
)

__version__ = "0.1.0"

__all__ = [
    "Attachment",
    "BatchEntryResult",
    "BatchError",
    "CredentialsError",
    "EmailAddress",
    "SESError",
    "SendBatchResult",
    "SendEmailParams",
    "SendEmailResult",
    "ValidationError",
    "WrapsEmail",
    "WrapsEmailError",
    "__version__",
]
