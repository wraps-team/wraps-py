"""Raw MIME message construction for sends with attachments.

Uses the stdlib ``email`` package, which handles multipart structure, header
encoding, and content-transfer-encoding correctly — so we don't hand-roll MIME.
"""

from __future__ import annotations

import base64
import mimetypes
from email.message import EmailMessage

from ..models import Attachment


def _attachment_bytes(att: Attachment) -> bytes:
    if isinstance(att.content, bytes):
        return att.content
    if att.encoding == "base64":
        return base64.b64decode(att.content)
    return att.content.encode("utf-8")


def _content_type(att: Attachment) -> tuple[str, str]:
    ctype = att.content_type or mimetypes.guess_type(att.filename)[0] or "application/octet-stream"
    maintype, _, subtype = ctype.partition("/")
    return maintype or "application", subtype or "octet-stream"


def build_mime(
    *,
    from_address: str,
    to: list[str],
    subject: str,
    cc: list[str] | None = None,
    reply_to: list[str] | None = None,
    html: str | None = None,
    text: str | None = None,
    attachments: list[Attachment] | None = None,
) -> bytes:
    """Build a complete RFC 5322 message (with attachments) as raw bytes.

    Bcc is intentionally omitted from the headers — it travels via the SES
    envelope (Destination) so recipients never see it.
    """
    msg = EmailMessage()
    msg["From"] = from_address
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    if reply_to:
        msg["Reply-To"] = ", ".join(reply_to)
    msg["Subject"] = subject

    # Body: prefer a text+html alternative; otherwise whichever was given.
    if text is not None and html is not None:
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
    elif html is not None:
        msg.set_content(html, subtype="html")
    else:
        msg.set_content(text or "")

    for att in attachments or []:
        maintype, subtype = _content_type(att)
        msg.add_attachment(
            _attachment_bytes(att),
            maintype=maintype,
            subtype=subtype,
            filename=att.filename,
        )

    return msg.as_bytes()
