"""Attachments: sends switch to SESv2 Raw content with a valid MIME message."""

from __future__ import annotations

import base64
import email
from email.message import Message

import httpx
import respx
from wraps.email import Attachment, WrapsEmail

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}
_URL = "https://email.us-east-1.amazonaws.com/v2/email/outbound-emails"


def _sent_payload(route: respx.Route) -> dict:
    import json

    return json.loads(route.calls.last.request.content)


def _decode_raw(payload: dict) -> Message:
    raw = base64.b64decode(payload["Content"]["Raw"]["Data"])
    return email.message_from_bytes(raw)


@respx.mock
def test_attachment_produces_raw_mime_with_file() -> None:
    route = respx.post(_URL).mock(
        return_value=httpx.Response(200, json={"MessageId": "m"}, headers={"x-amzn-requestid": "r"})
    )

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as client:
        client.send(
            from_="you@example.com",
            to="user@example.com",
            bcc="hidden@example.com",
            subject="Report",
            html="<h1>See attached</h1>",
            text="See attached",
            attachments=[
                Attachment(filename="report.csv", content="a,b\n1,2\n", content_type="text/csv")
            ],
        )

    payload = _sent_payload(route)
    # Raw content path, not Simple.
    assert "Raw" in payload["Content"]
    # Bcc rides the envelope, not the MIME headers.
    assert payload["Destination"]["BccAddresses"] == ["hidden@example.com"]

    msg = _decode_raw(payload)
    assert msg.is_multipart()
    assert msg["Subject"] == "Report"
    assert "hidden@example.com" not in msg.as_string()  # bcc not leaked into headers

    filenames = [p.get_filename() for p in msg.walk() if p.get_filename()]
    assert "report.csv" in filenames


@respx.mock
def test_binary_attachment_roundtrips() -> None:
    route = respx.post(_URL).mock(
        return_value=httpx.Response(200, json={"MessageId": "m"}, headers={"x-amzn-requestid": "r"})
    )

    blob = bytes(range(256))
    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as client:
        client.send(
            from_="you@example.com",
            to="user@example.com",
            subject="Binary",
            text="body",
            attachments=[Attachment(filename="data.bin", content=blob)],
        )

    msg = _decode_raw(_sent_payload(route))
    part = next(p for p in msg.walk() if p.get_filename() == "data.bin")
    assert part.get_payload(decode=True) == blob
