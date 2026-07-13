"""SESv2 request builders and response parsers.

These functions are I/O-free: they turn typed params into a signed-ready request
tuple and turn a raw response into a result (or raise). The sync and async
clients both drive these, so all wire logic lives in one place.

SESv2 uses a REST-JSON protocol; the SigV4 signing name is ``ses``.
"""

from __future__ import annotations

import base64
import json
from typing import Any, NoReturn

SERVICE = "ses"


def endpoint(region: str) -> str:
    return f"https://email.{region}.amazonaws.com"


def build_send_email(
    *,
    region: str,
    from_address: str,
    to: list[str],
    subject: str,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    reply_to: list[str] | None = None,
    html: str | None = None,
    text: str | None = None,
    configuration_set_name: str | None = None,
    tags: dict[str, str] | None = None,
) -> tuple[str, str, dict[str, str], bytes]:
    """Build the (method, url, headers, body) tuple for SESv2 SendEmail.

    Uses ``Simple`` content — html and/or text. Raw MIME (attachments) is a
    separate builder added in a later milestone.
    """
    destination: dict[str, Any] = {"ToAddresses": to}
    if cc:
        destination["CcAddresses"] = cc
    if bcc:
        destination["BccAddresses"] = bcc

    body_content: dict[str, Any] = {}
    if html is not None:
        body_content["Html"] = {"Data": html}
    if text is not None:
        body_content["Text"] = {"Data": text}

    payload: dict[str, Any] = {
        "FromEmailAddress": from_address,
        "Destination": destination,
        "Content": {"Simple": {"Subject": {"Data": subject}, "Body": body_content}},
    }
    if reply_to:
        payload["ReplyToAddresses"] = reply_to
    if configuration_set_name:
        payload["ConfigurationSetName"] = configuration_set_name
    if tags:
        payload["EmailTags"] = [{"Name": k, "Value": v} for k, v in tags.items()]

    body = json.dumps(payload).encode("utf-8")
    url = f"{endpoint(region)}/v2/email/outbound-emails"
    headers = {"Content-Type": "application/json"}
    return "POST", url, headers, body


def build_send_raw_email(
    *,
    region: str,
    from_address: str,
    to: list[str],
    raw_message: bytes,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    configuration_set_name: str | None = None,
    tags: dict[str, str] | None = None,
) -> tuple[str, str, dict[str, str], bytes]:
    """Build a SESv2 SendEmail request using ``Raw`` content (for attachments).

    The MIME message carries From/To/Cc/Subject headers; the ``Destination`` is
    the SES envelope and is what actually determines delivery (including Bcc).
    """
    destination: dict[str, Any] = {"ToAddresses": to}
    if cc:
        destination["CcAddresses"] = cc
    if bcc:
        destination["BccAddresses"] = bcc

    payload: dict[str, Any] = {
        "FromEmailAddress": from_address,
        "Destination": destination,
        "Content": {"Raw": {"Data": base64.b64encode(raw_message).decode("ascii")}},
    }
    if configuration_set_name:
        payload["ConfigurationSetName"] = configuration_set_name
    if tags:
        payload["EmailTags"] = [{"Name": k, "Value": v} for k, v in tags.items()]

    body = json.dumps(payload).encode("utf-8")
    url = f"{endpoint(region)}/v2/email/outbound-emails"
    headers = {"Content-Type": "application/json"}
    return "POST", url, headers, body


def parse_send_email(status: int, headers: dict[str, str], body: bytes) -> dict[str, str]:
    """Return {message_id, request_id} or raise SESError on a non-2xx response."""
    request_id = headers.get("x-amzn-requestid") or headers.get("x-amzn-RequestId", "")
    if 200 <= status < 300:
        data = json.loads(body) if body else {}
        return {"message_id": data.get("MessageId", ""), "request_id": request_id}

    _raise_ses_error(status, headers, body, request_id)


def _raise_ses_error(
    status: int, headers: dict[str, str], body: bytes, request_id: str
) -> NoReturn:
    from ..errors import SESError

    code = "UnknownError"
    message = body.decode("utf-8", "replace")
    try:
        data = json.loads(body)
        # SESv2 surfaces the error type in the __type header or body.
        code = (
            headers.get("x-amzn-ErrorType", "").split(":")[0]
            or data.get("__type", "").split("#")[-1]
            or code
        )
        message = data.get("message") or data.get("Message") or message
    except (json.JSONDecodeError, ValueError):
        pass

    # 5xx and throttling are retryable; 4xx validation errors are not.
    retryable = status >= 500 or code in {"ThrottlingException", "TooManyRequestsException"}
    raise SESError(message, code=code, request_id=request_id, retryable=retryable, status=status)
