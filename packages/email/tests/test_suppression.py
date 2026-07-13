"""Account-level suppression list: add, get (incl. 404), remove, list."""

from __future__ import annotations

import json

import httpx
import respx
from wraps.email import WrapsEmail

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}
_BASE = "https://email.us-east-1.amazonaws.com/v2/email/suppression/addresses"


def _client() -> WrapsEmail:
    return WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS)


@respx.mock
def test_add_puts_email_and_reason() -> None:
    route = respx.put(_BASE).mock(return_value=httpx.Response(200))

    with _client() as email:
        email.suppression.add("bad@example.com", "COMPLAINT")

    body = json.loads(route.calls.last.request.content)
    assert body == {"EmailAddress": "bad@example.com", "Reason": "COMPLAINT"}


@respx.mock
def test_get_returns_entry() -> None:
    respx.get(f"{_BASE}/bad@example.com").mock(
        return_value=httpx.Response(
            200,
            json={
                "SuppressedDestination": {
                    "EmailAddress": "bad@example.com",
                    "Reason": "BOUNCE",
                    "LastUpdateTime": 1_700_000_000,
                }
            },
        )
    )

    with _client() as email:
        entry = email.suppression.get("bad@example.com")

    assert entry is not None
    assert entry.email == "bad@example.com"
    assert entry.reason == "BOUNCE"
    assert entry.last_update_time is not None


@respx.mock
def test_get_missing_returns_none() -> None:
    respx.get(f"{_BASE}/clean@example.com").mock(
        return_value=httpx.Response(404, json={"message": "not found"})
    )

    with _client() as email:
        assert email.suppression.get("clean@example.com") is None


@respx.mock
def test_list_filters_by_reason() -> None:
    route = respx.get(url__startswith=_BASE).mock(
        return_value=httpx.Response(
            200,
            json={
                "SuppressedDestinationSummaries": [
                    {"EmailAddress": "a@x.com", "Reason": "BOUNCE"},
                ],
                "NextToken": "n",
            },
        )
    )

    with _client() as email:
        page = email.suppression.list(reason="BOUNCE")

    assert [e.email for e in page.entries] == ["a@x.com"]
    assert page.next_token == "n"
    assert "Reason=BOUNCE" in str(route.calls.last.request.url)


@respx.mock
def test_remove_issues_delete() -> None:
    route = respx.delete(f"{_BASE}/bad@example.com").mock(return_value=httpx.Response(200))

    with _client() as email:
        email.suppression.remove("bad@example.com")

    assert route.called
