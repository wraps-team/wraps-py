"""Offline verification that our SigV4 signing produces a valid Authorization
header, and that request building / response parsing round-trip correctly.

No network: httpx is mocked with respx so we assert the exact signed request.
"""

from __future__ import annotations

import httpx
import respx
from wraps.email import SESError, WrapsEmail

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}


@respx.mock
def test_send_signs_and_posts() -> None:
    route = respx.post("https://email.us-east-1.amazonaws.com/v2/email/outbound-emails").mock(
        return_value=httpx.Response(
            200,
            json={"MessageId": "msg-abc"},
            headers={"x-amzn-requestid": "req-123"},
        )
    )

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email:
        result = email.send(
            from_="you@example.com",
            to="user@example.com",
            subject="Hi",
            html="<h1>Hello</h1>",
        )

    assert result.message_id == "msg-abc"
    assert result.request_id == "req-123"

    request = route.calls.last.request
    auth = request.headers["authorization"]
    assert auth.startswith("AWS4-HMAC-SHA256 Credential=AKIAEXAMPLE/")
    assert "/us-east-1/ses/aws4_request" in auth
    assert "x-amz-date" in request.headers


@respx.mock
def test_ses_error_is_raised() -> None:
    respx.post("https://email.us-east-1.amazonaws.com/v2/email/outbound-emails").mock(
        return_value=httpx.Response(
            400,
            json={"__type": "MessageRejected", "message": "Email address is not verified."},
            headers={"x-amzn-requestid": "req-err"},
        )
    )

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email:
        try:
            email.send(from_="x@y.com", to="z@w.com", subject="s", text="t")
        except SESError as exc:
            assert exc.code == "MessageRejected"
            assert exc.retryable is False
            assert exc.request_id == "req-err"
        else:
            raise AssertionError("expected SESError")
