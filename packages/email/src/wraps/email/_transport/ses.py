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


def _request_id(headers: dict[str, str]) -> str:
    return headers.get("x-amzn-requestid") or headers.get("x-amzn-RequestId", "")


def raise_for_status(status: int, headers: dict[str, str], body: bytes) -> str:
    """Return the request id on a 2xx response, else raise SESError."""
    request_id = _request_id(headers)
    if 200 <= status < 300:
        return request_id
    _raise_ses_error(status, headers, body, request_id)


def parse_send_email(status: int, headers: dict[str, str], body: bytes) -> dict[str, str]:
    """Return {message_id, request_id} or raise SESError on a non-2xx response."""
    request_id = raise_for_status(status, headers, body)
    data = json.loads(body) if body else {}
    return {"message_id": data.get("MessageId", ""), "request_id": request_id}


def parse_empty(status: int, headers: dict[str, str], body: bytes) -> str:
    """For create/update/delete: raise on error, return request id on success."""
    return raise_for_status(status, headers, body)


def _template_content(subject: str, html: str | None, text: str | None) -> dict[str, str]:
    content = {"Subject": subject}
    if html is not None:
        content["Html"] = html
    if text is not None:
        content["Text"] = text
    return content


def build_create_template(
    *, region: str, name: str, subject: str, html: str | None = None, text: str | None = None
) -> tuple[str, str, dict[str, str], bytes]:
    payload = {"TemplateName": name, "TemplateContent": _template_content(subject, html, text)}
    body = json.dumps(payload).encode("utf-8")
    return (
        "POST",
        f"{endpoint(region)}/v2/email/templates",
        {"Content-Type": "application/json"},
        body,
    )


def build_update_template(
    *, region: str, name: str, subject: str, html: str | None = None, text: str | None = None
) -> tuple[str, str, dict[str, str], bytes]:
    payload = {"TemplateContent": _template_content(subject, html, text)}
    body = json.dumps(payload).encode("utf-8")
    url = f"{endpoint(region)}/v2/email/templates/{name}"
    return "PUT", url, {"Content-Type": "application/json"}, body


def build_get_template(*, region: str, name: str) -> tuple[str, str, dict[str, str], bytes]:
    return "GET", f"{endpoint(region)}/v2/email/templates/{name}", {}, b""


def build_delete_template(*, region: str, name: str) -> tuple[str, str, dict[str, str], bytes]:
    return "DELETE", f"{endpoint(region)}/v2/email/templates/{name}", {}, b""


def build_list_templates(
    *, region: str, page_size: int | None = None, next_token: str | None = None
) -> tuple[str, str, dict[str, str], bytes]:
    params = []
    if page_size is not None:
        params.append(f"PageSize={page_size}")
    if next_token is not None:
        params.append(f"NextToken={next_token}")
    query = f"?{'&'.join(params)}" if params else ""
    return "GET", f"{endpoint(region)}/v2/email/templates{query}", {}, b""


def parse_get_template(status: int, headers: dict[str, str], body: bytes) -> dict[str, Any]:
    raise_for_status(status, headers, body)
    data = json.loads(body) if body else {}
    content = data.get("TemplateContent", {})
    return {
        "name": data.get("TemplateName", ""),
        "subject": content.get("Subject", ""),
        "html": content.get("Html"),
        "text": content.get("Text"),
    }


def parse_list_templates(status: int, headers: dict[str, str], body: bytes) -> dict[str, Any]:
    raise_for_status(status, headers, body)
    data = json.loads(body) if body else {}
    templates = [
        {"name": t.get("TemplateName", ""), "created_at": t.get("CreatedTimestamp")}
        for t in data.get("TemplatesMetadata", [])
    ]
    return {"templates": templates, "next_token": data.get("NextToken")}


def build_send_templated_email(
    *,
    region: str,
    from_address: str,
    to: list[str],
    template_name: str,
    template_data: dict[str, Any],
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    reply_to: list[str] | None = None,
    configuration_set_name: str | None = None,
    tags: dict[str, str] | None = None,
) -> tuple[str, str, dict[str, str], bytes]:
    destination: dict[str, Any] = {"ToAddresses": to}
    if cc:
        destination["CcAddresses"] = cc
    if bcc:
        destination["BccAddresses"] = bcc

    payload: dict[str, Any] = {
        "FromEmailAddress": from_address,
        "Destination": destination,
        "Content": {
            "Template": {
                "TemplateName": template_name,
                "TemplateData": json.dumps(template_data),
            }
        },
    }
    if reply_to:
        payload["ReplyToAddresses"] = reply_to
    if configuration_set_name:
        payload["ConfigurationSetName"] = configuration_set_name
    if tags:
        payload["EmailTags"] = [{"Name": k, "Value": v} for k, v in tags.items()]

    body = json.dumps(payload).encode("utf-8")
    url = f"{endpoint(region)}/v2/email/outbound-emails"
    return "POST", url, {"Content-Type": "application/json"}, body


def build_put_suppressed(
    *, region: str, email: str, reason: str
) -> tuple[str, str, dict[str, str], bytes]:
    payload = {"EmailAddress": email, "Reason": reason}
    body = json.dumps(payload).encode("utf-8")
    url = f"{endpoint(region)}/v2/email/suppression/addresses"
    return "PUT", url, {"Content-Type": "application/json"}, body


def build_get_suppressed(*, region: str, email: str) -> tuple[str, str, dict[str, str], bytes]:
    return "GET", f"{endpoint(region)}/v2/email/suppression/addresses/{email}", {}, b""


def build_delete_suppressed(*, region: str, email: str) -> tuple[str, str, dict[str, str], bytes]:
    return "DELETE", f"{endpoint(region)}/v2/email/suppression/addresses/{email}", {}, b""


def build_list_suppressed(
    *,
    region: str,
    reason: str | None = None,
    page_size: int | None = None,
    next_token: str | None = None,
) -> tuple[str, str, dict[str, str], bytes]:
    params = []
    if reason is not None:
        params.append(f"Reason={reason}")
    if page_size is not None:
        params.append(f"PageSize={page_size}")
    if next_token is not None:
        params.append(f"NextToken={next_token}")
    query = f"?{'&'.join(params)}" if params else ""
    url = f"{endpoint(region)}/v2/email/suppression/addresses{query}"
    return "GET", url, {}, b""


def parse_get_suppressed(status: int, headers: dict[str, str], body: bytes) -> dict[str, Any]:
    raise_for_status(status, headers, body)
    data = json.loads(body) if body else {}
    dest = data.get("SuppressedDestination", {})
    return {
        "email": dest.get("EmailAddress", ""),
        "reason": dest.get("Reason", ""),
        "last_update_time": dest.get("LastUpdateTime"),
    }


def parse_list_suppressed(status: int, headers: dict[str, str], body: bytes) -> dict[str, Any]:
    raise_for_status(status, headers, body)
    data = json.loads(body) if body else {}
    entries = [
        {
            "email": s.get("EmailAddress", ""),
            "reason": s.get("Reason", ""),
            "last_update_time": s.get("LastUpdateTime"),
        }
        for s in data.get("SuppressedDestinationSummaries", [])
    ]
    return {"entries": entries, "next_token": data.get("NextToken")}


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
