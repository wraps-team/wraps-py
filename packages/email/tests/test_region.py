"""Region resolution.

The client used to hardcode ``us-east-1`` and push it onto the botocore
session, so a developer in another region followed the README, sent, and got
"Email address is not verified" from a region their domain was never verified
in. These tests pin the documented priority order and prove the request
actually leaves for the resolved region.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx
from botocore.session import Session
from wraps.email import WrapsEmail
from wraps.email._transport import sandbox
from wraps.email._transport.credentials import CredentialResolver, build_session
from wraps.email._transport.region import DEFAULT_REGION, ResolvedRegion, resolve_region

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}


def _mock_send(region: str) -> respx.Route:
    return respx.post(f"https://email.{region}.amazonaws.com/v2/email/outbound-emails").mock(
        return_value=httpx.Response(
            200, json={"MessageId": "msg-1"}, headers={"x-amzn-requestid": "req-1"}
        )
    )


def _write_profile_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, region: str) -> None:
    config = tmp_path / "profile-config"
    config.write_text(f"[default]\nregion = {region}\n")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(config))


def test_defaults_to_us_east_1_when_nothing_is_configured() -> None:
    with WrapsEmail(credentials=_STATIC_CREDS) as email:
        assert email.region == "us-east-1"
        assert "default" in email.region_source


@respx.mock
def test_aws_region_env_var_is_honoured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    route = _mock_send("eu-west-1")

    with WrapsEmail(credentials=_STATIC_CREDS) as email:
        assert email.region == "eu-west-1"
        assert email.region_source == "$AWS_REGION"
        email.send(from_="you@example.com", to="user@example.com", subject="Hi", text="Hello")

    # The request must actually leave for eu-west-1, signed for eu-west-1.
    request = route.calls.last.request
    assert request.url.host == "email.eu-west-1.amazonaws.com"
    assert "/eu-west-1/ses/aws4_request" in request.headers["authorization"]


def test_aws_default_region_env_var_is_honoured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-southeast-2")

    with WrapsEmail(credentials=_STATIC_CREDS) as email:
        assert email.region == "ap-southeast-2"
        assert email.region_source == "$AWS_DEFAULT_REGION"


def test_aws_region_wins_over_aws_default_region(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-southeast-2")

    with WrapsEmail(credentials=_STATIC_CREDS) as email:
        assert email.region == "eu-central-1"


def test_profile_region_is_used_when_no_env_var(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_profile_config(tmp_path, monkeypatch, "eu-north-1")

    with WrapsEmail(credentials=_STATIC_CREDS) as email:
        assert email.region == "eu-north-1"
        assert "profile" in email.region_source


def test_env_var_wins_over_profile_region(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_profile_config(tmp_path, monkeypatch, "eu-north-1")
    monkeypatch.setenv("AWS_REGION", "us-west-2")

    with WrapsEmail(credentials=_STATIC_CREDS) as email:
        assert email.region == "us-west-2"


def test_explicit_region_wins_over_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-southeast-2")

    with WrapsEmail(region="us-west-1", credentials=_STATIC_CREDS) as email:
        assert email.region == "us-west-1"
        assert email.region_source == "the region= argument"


def test_missing_profile_does_not_break_region_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bad profile is credential resolution's problem to report, not ours."""
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    resolved = resolve_region(None, build_session("no-such-profile"))
    assert resolved.name == "eu-west-1"


def test_resolver_does_not_push_region_onto_the_session() -> None:
    """Regression: the resolver used to call session.set_config_variable("region"),
    overriding whatever the environment or profile had already resolved."""
    session = Session()
    CredentialResolver(session=session, credentials=_STATIC_CREDS, region="us-east-1")
    assert session.get_config_variable("region") is None


def test_is_default_is_carried_as_data_not_inferred_from_the_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``is_default`` gates the escalated region guidance in sandbox.py.

    It used to be derived by comparing ``source`` against the exact prose of the
    fallback message, so rewording that user-facing string silently turned the
    escalation off. Assert the flag, and assert it survives a reworded source.
    """
    for variable in ("AWS_REGION", "AWS_DEFAULT_REGION"):
        monkeypatch.delenv(variable, raising=False)

    fell_back = resolve_region(None, build_session(None))
    assert fell_back.name == DEFAULT_REGION
    assert fell_back.is_default is True

    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    from_env = resolve_region(None, build_session(None))
    assert from_env.is_default is False

    reworded = ResolvedRegion(DEFAULT_REGION, "some other wording entirely", is_default=True)
    assert reworded.is_default is True


def test_default_region_escalates_the_sandbox_guidance() -> None:
    """The fallback region is the case where a region mismatch is most likely,
    so the guidance says so rather than treating it as one possibility of many."""
    escalated = sandbox.guidance(
        region=ResolvedRegion(DEFAULT_REGION, "the built-in default", is_default=True),
        original_message="Email address is not verified.",
    )
    assert "almost certainly the cause" in escalated

    explicit = sandbox.guidance(
        region=ResolvedRegion("eu-west-1", "$AWS_REGION"),
        original_message="Email address is not verified.",
    )
    assert "almost certainly the cause" not in explicit
    assert "eu-west-1" in explicit
