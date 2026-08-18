"""wraps-email — send email via AWS SES from Python."""

from __future__ import annotations

from ._transport.sandbox import SES_SIMULATOR_SUCCESS
from ._version import VERSION as __version__
from .client import WrapsEmail
from .errors import (
    CredentialsError,
    SandboxError,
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
    SuppressionEntry,
    SuppressionListResult,
    SuppressionReason,
    Template,
    TemplateListResult,
    TemplateMetadata,
)

__all__ = [
    "SES_SIMULATOR_SUCCESS",
    "Attachment",
    "BatchEntryResult",
    "CredentialsError",
    "EmailAddress",
    "SESError",
    "SandboxError",
    "SendBatchResult",
    "SendEmailParams",
    "SendEmailResult",
    "SuppressionEntry",
    "SuppressionListResult",
    "SuppressionReason",
    "Template",
    "TemplateListResult",
    "TemplateMetadata",
    "ValidationError",
    "WrapsEmail",
    "WrapsEmailError",
    "__version__",
]
