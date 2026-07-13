"""Batch send: concurrency, per-entry results, partial failure, fail-fast input."""

from __future__ import annotations

import httpx
import pytest
import respx
from wraps.email import SendEmailParams, WrapsEmail

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}
_URL = "https://email.us-east-1.amazonaws.com/v2/email/outbound-emails"


def _client() -> WrapsEmail:
    return WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS)


@respx.mock
def test_batch_all_succeed_preserves_order() -> None:
    counter = {"n": 0}

    def responder(request: httpx.Request) -> httpx.Response:
        counter["n"] += 1
        return httpx.Response(
            200, json={"MessageId": f"msg-{counter['n']}"}, headers={"x-amzn-requestid": "r"}
        )

    respx.post(_URL).mock(side_effect=responder)

    entries = [
        {"from_": "a@x.com", "to": "1@y.com", "subject": "s", "text": "t"},
        SendEmailParams(from_="b@x.com", to="2@y.com", subject="s", text="t"),
    ]
    with _client() as email:
        result = email.send_batch(entries)

    assert result.success_count == 2
    assert result.failure_count == 0
    assert [r.index for r in result.results] == [0, 1]
    assert all(r.success and r.message_id for r in result.results)


@respx.mock
def test_batch_partial_failure_does_not_abort() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if b"reject@y.com" in request.content:
            return httpx.Response(
                400,
                json={"__type": "MessageRejected", "message": "not verified"},
                headers={"x-amzn-requestid": "r"},
            )
        return httpx.Response(200, json={"MessageId": "ok"}, headers={"x-amzn-requestid": "r"})

    respx.post(_URL).mock(side_effect=responder)

    entries = [
        {"from_": "a@x.com", "to": "good@y.com", "subject": "s", "text": "t"},
        {"from_": "a@x.com", "to": "reject@y.com", "subject": "s", "text": "t"},
    ]
    with _client() as email:
        result = email.send_batch(entries)

    assert result.success_count == 1
    assert result.failure_count == 1
    failed = result.results[1]
    assert failed.success is False
    assert failed.error_code == "MessageRejected"
    assert failed.message_id is None


@respx.mock
def test_batch_malformed_entry_fails_fast() -> None:
    route = respx.post(_URL).mock(return_value=httpx.Response(200, json={"MessageId": "x"}))

    with _client() as email, pytest.raises(Exception):  # noqa: B017 - pydantic ValidationError
        email.send_batch([{"to": "1@y.com", "subject": "s", "text": "t"}])  # missing from_

    assert route.call_count == 0  # nothing sent
