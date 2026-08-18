"""Credential resolution: when it happens, and what escapes when it fails.

Two behaviours are pinned here. Resolution is lazy, so the documented
``try/except CredentialsError`` around ``send()`` actually fires. And every
botocore failure below the SDK — a missing profile, an expired SSO session —
comes back as ``CredentialsError`` carrying the neutral option list, instead of
a raw botocore exception the caller never imported.
"""

from __future__ import annotations

import httpx
import pytest
import respx
from botocore.credentials import Credentials, ReadOnlyCredentials
from botocore.exceptions import UnauthorizedSSOTokenError
from wraps.email import CredentialsError, WrapsEmail, WrapsEmailError

_ALL_OPTIONS = ("aws sso login", "access_key_id", "AWS_ACCESS_KEY_ID", "AWS_PROFILE")
_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}


def _assert_lists_every_option(message: str) -> None:
    """The credential message must offer all four options, unranked."""
    for option in _ALL_OPTIONS:
        assert option in message


def test_credentials_error_is_a_wraps_email_error() -> None:
    assert issubclass(CredentialsError, WrapsEmailError)


def test_constructor_does_not_resolve_credentials() -> None:
    """Constructing a client must not touch the credential chain — the README
    catches CredentialsError around send(), and module-scope construction is
    common."""
    client = WrapsEmail()
    assert client.region == "us-east-1"
    client.close()


def test_missing_credentials_surface_from_send() -> None:
    with WrapsEmail(region="us-east-1") as email, pytest.raises(CredentialsError) as caught:
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    message = str(caught.value)
    assert "No AWS credentials found" in message
    _assert_lists_every_option(message)


def test_incomplete_static_credentials_are_reported() -> None:
    with (
        WrapsEmail(region="us-east-1", credentials={"access_key_id": "AKIA"}) as email,
        pytest.raises(CredentialsError) as caught,
    ):
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    assert "secret_access_key" in str(caught.value)


def test_unknown_profile_reaches_the_credential_message() -> None:
    with (
        WrapsEmail(region="us-east-1", profile="definitely-not-a-profile") as email,
        pytest.raises(CredentialsError) as caught,
    ):
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    message = str(caught.value)
    assert "definitely-not-a-profile" in message
    _assert_lists_every_option(message)


def test_expired_sso_token_reaches_the_credential_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expired SSO is a daily event for SSO users. It used to escape as a raw
    botocore exception, skipping this SDK's own guidance entirely."""

    def _expired(self: Credentials) -> ReadOnlyCredentials:
        raise UnauthorizedSSOTokenError()

    monkeypatch.setattr(Credentials, "get_frozen_credentials", _expired)

    with (
        WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email,
        pytest.raises(CredentialsError) as caught,
    ):
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    message = str(caught.value)
    assert "expired" in message
    _assert_lists_every_option(message)


@respx.mock
def test_credentials_are_resolved_once_and_reused() -> None:
    route = respx.post("https://email.us-east-1.amazonaws.com/v2/email/outbound-emails").mock(
        return_value=httpx.Response(200, json={"MessageId": "m"}, headers={"x-amzn-requestid": "r"})
    )

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email:
        assert email._creds._botocore_creds is None
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")
        first = email._creds._botocore_creds
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")
        assert email._creds._botocore_creds is first

    assert route.call_count == 2
