"""SES sandbox / unverified-recipient recovery.

"Email address is not verified" is what a sandboxed account *and* a
region mismatch both look like. These tests pin that the SDK names both causes
and hands back the mailbox-simulator escape hatch instead of forwarding AWS's
bare string.
"""

from __future__ import annotations

import httpx
import pytest
import respx
from wraps.email import (
    SES_SIMULATOR_SUCCESS,
    SandboxError,
    SESError,
    WrapsEmail,
    WrapsEmailError,
)

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}
_ENDPOINT = "https://email.us-east-1.amazonaws.com/v2/email/outbound-emails"


def _mock_rejection(
    code: str = "MessageRejected", message: str = "Email address is not verified."
) -> None:
    respx.post(_ENDPOINT).mock(
        return_value=httpx.Response(
            400,
            json={"__type": code, "message": message},
            headers={"x-amzn-requestid": "req-err"},
        )
    )


@respx.mock
def test_unverified_recipient_raises_sandbox_error() -> None:
    _mock_rejection()

    with (
        WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email,
        pytest.raises(SandboxError) as caught,
    ):
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    message = str(caught.value)
    assert SES_SIMULATOR_SUCCESS in message
    assert "sandbox" in message.lower()
    assert "production access" in message
    # Honest about what the SDK cannot do for the caller.
    assert "cannot do it for you" in message
    # The untouched AWS text is still available.
    assert caught.value.original_message == "Email address is not verified."
    assert "Email address is not verified." in message
    assert caught.value.code == "MessageRejected"
    assert caught.value.request_id == "req-err"


@respx.mock
def test_sandbox_error_names_the_region_and_where_it_came_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A region mismatch must be distinguishable from a sandbox block."""
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    _mock_rejection()

    with WrapsEmail(credentials=_STATIC_CREDS) as email, pytest.raises(SandboxError) as caught:
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    message = str(caught.value)
    assert "us-east-1" in message
    assert "$AWS_REGION" in message
    assert "Wrong region" in message
    assert "AWS_REGION=" in message


@respx.mock
def test_sandbox_error_flags_a_defaulted_region_as_the_likely_cause() -> None:
    """With no region configured anywhere, the region is the prime suspect."""
    _mock_rejection()

    with WrapsEmail(credentials=_STATIC_CREDS) as email, pytest.raises(SandboxError) as caught:
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    message = str(caught.value)
    assert "nothing configured a region" in message
    assert "almost certainly the cause" in message


@respx.mock
def test_sandbox_error_is_catchable_as_ses_error() -> None:
    """Existing `except SESError` handlers must keep working."""
    _mock_rejection()

    with (
        WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email,
        pytest.raises(SESError),
    ):
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    assert issubclass(SandboxError, SESError)
    assert issubclass(SandboxError, WrapsEmailError)


@respx.mock
def test_other_ses_errors_are_left_alone() -> None:
    """Only the verification case gets the guidance; everything else is verbatim."""
    _mock_rejection(code="ThrottlingException", message="Maximum sending rate exceeded.")

    with (
        WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email,
        pytest.raises(SESError) as caught,
    ):
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="t")

    assert not isinstance(caught.value, SandboxError)
    assert str(caught.value) == "Maximum sending rate exceeded."
    assert caught.value.retryable is True


@respx.mock
def test_send_template_also_gets_sandbox_guidance() -> None:
    _mock_rejection()

    with (
        WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email,
        pytest.raises(SandboxError) as caught,
    ):
        email.send_template(template="welcome", from_="you@example.com", to="user@example.com")

    assert SES_SIMULATOR_SUCCESS in str(caught.value)


@respx.mock
def test_batch_entries_carry_the_sandbox_guidance() -> None:
    """A batch never raises, so the guidance has to ride the entry result."""
    _mock_rejection()

    with WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS) as email:
        result = email.send_batch(
            [{"from_": "you@example.com", "to": "user@example.com", "subject": "Hi", "text": "t"}]
        )

    assert result.failure_count == 1
    entry = result.results[0]
    assert entry.error_code == "MessageRejected"
    assert entry.error is not None
    assert SES_SIMULATOR_SUCCESS in entry.error
