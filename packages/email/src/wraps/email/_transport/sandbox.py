"""SES sandbox / unverified-recipient recovery guidance.

Every new AWS account starts in the SES sandbox and can only send to verified
recipients — the single most common reason a first send fails. SES reports it as
``MessageRejected`` with "Email address is not verified", which is *also* what
you get when the identity is verified in a different region than the one being
called. The guidance below names both causes, because the raw error cannot tell
them apart and a caller who assumes "sandbox" will re-verify an already-verified
domain.

The ranked options mirror the Wraps MCP server's recovery message, including the
mailbox-simulator trick that proves sending works without production access, and
the honest statement that no SDK can grant production access for you.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..errors import SESError
    from .region import ResolvedRegion

SES_SIMULATOR_SUCCESS = "success@simulator.amazonses.com"


def is_unverified_recipient_error(exc: SESError) -> bool:
    """True when SES refused the send for a verification/sandbox reason."""
    message = str(exc)
    return (
        exc.code == "MessageRejected" or "MessageRejected" in message or "not verified" in message
    )


def guidance(*, region: ResolvedRegion, original_message: str) -> str:
    """Build the actionable message for an unverified-recipient rejection."""
    region_note = (
        f"This client used {region.name}, from {region.source}."
        if not region.is_default
        else (
            f"This client used {region.name} — {region.source}. If your identity "
            f"lives elsewhere this is almost certainly the cause."
        )
    )

    return "\n".join(
        [
            "SES rejected this send because the address is not verified.",
            "",
            "Two different problems produce this identical error. Check them in this order:",
            "",
            f"1. Wrong region. SES identities are per-region — a domain verified in one "
            f"region does not exist in another. {region_note}",
            '   Point the client at the region you verified in: WrapsEmail(region="eu-west-1"), '
            "or export AWS_REGION=eu-west-1.",
            "2. SES sandbox. A new AWS account can only send to verified recipients until "
            "AWS grants production access.",
            "",
            "You do NOT need production access to prove sending works. Options, cheapest first:",
            f'  a. Send to the AWS mailbox simulator: to="{SES_SIMULATOR_SUCCESS}". AWS '
            "pre-verifies it, so it needs no recipient verification and produces a real "
            "Delivery event. Your from address must already be verified (it is, since this "
            "send reached SES).",
            "  b. Verify the intended recipient as an SES identity in this region, then retry. "
            "Verified identities can both send and receive while in the sandbox.",
            "  c. Request SES production access to send to anyone. That is an AWS support "
            "review — this SDK cannot do it for you.",
            "",
            f"Original SES error: {original_message}",
        ]
    )


def wrap_send_error(exc: SESError, *, region: ResolvedRegion) -> SESError:
    """Upgrade an unverified-recipient rejection to :class:`SandboxError`.

    Returns the original error untouched for every other SES failure.
    """
    from ..errors import SandboxError

    if not is_unverified_recipient_error(exc):
        return exc

    original = str(exc)
    return SandboxError(
        guidance(region=region, original_message=original),
        code=exc.code,
        original_message=original,
        request_id=exc.request_id,
        retryable=exc.retryable,
        status=exc.status,
    )
