"""AWS user-agent tagging.

Wraps-originated SES calls used to be indistinguishable from any other SES
traffic in the customer's account. The tag carries the SDK name and version and
nothing else — no usage data leaves the caller's machine.
"""

from __future__ import annotations

from importlib.metadata import version

import httpx
import respx
from wraps.email import WrapsEmail
from wraps.email._version import USER_AGENT, VERSION

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}


def test_user_agent_version_comes_from_package_metadata() -> None:
    assert version("wraps-email") == VERSION
    assert f"wraps-email-py/{VERSION}" == USER_AGENT


@respx.mock
def test_ses_requests_carry_the_user_agent() -> None:
    route = respx.post("https://email.us-east-1.amazonaws.com/v2/email/outbound-emails").mock(
        return_value=httpx.Response(200, json={"MessageId": "m"}, headers={"x-amzn-requestid": "r"})
    )

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email:
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    request = route.calls.last.request
    assert request.headers["user-agent"] == USER_AGENT


@respx.mock
def test_user_agent_is_not_part_of_the_signature() -> None:
    """SigV4 excludes user-agent, so tagging can never invalidate a signature."""
    route = respx.get("https://email.us-east-1.amazonaws.com/v2/email/suppression/addresses").mock(
        return_value=httpx.Response(
            200, json={"SuppressedDestinationSummaries": []}, headers={"x-amzn-requestid": "r"}
        )
    )

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email:
        email.suppression.list()

    request = route.calls.last.request
    signed_headers = request.headers["authorization"].split("SignedHeaders=")[1].split(",")[0]
    assert "user-agent" not in signed_headers
    assert request.headers["user-agent"] == USER_AGENT
