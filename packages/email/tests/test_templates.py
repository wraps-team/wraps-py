"""SES-stored template CRUD and templated send — wire format via respx."""

from __future__ import annotations

import json

import httpx
import respx
from wraps.email import WrapsEmail

_STATIC_CREDS = {"access_key_id": "AKIAEXAMPLE", "secret_access_key": "secret123"}
_BASE = "https://email.us-east-1.amazonaws.com/v2/email/templates"
_SEND = "https://email.us-east-1.amazonaws.com/v2/email/outbound-emails"


def _client() -> WrapsEmail:
    return WrapsEmail(region="us-east-1", credentials=_STATIC_CREDS)


@respx.mock
def test_create_template_posts_content() -> None:
    route = respx.post(_BASE).mock(return_value=httpx.Response(200))

    with _client() as email:
        email.templates.create(
            name="welcome", subject="Hi {{name}}", html="<h1>{{name}}</h1>", text="{{name}}"
        )

    body = json.loads(route.calls.last.request.content)
    assert body["TemplateName"] == "welcome"
    assert body["TemplateContent"] == {
        "Subject": "Hi {{name}}",
        "Html": "<h1>{{name}}</h1>",
        "Text": "{{name}}",
    }


@respx.mock
def test_get_template_parses_content() -> None:
    respx.get(f"{_BASE}/welcome").mock(
        return_value=httpx.Response(
            200,
            json={
                "TemplateName": "welcome",
                "TemplateContent": {"Subject": "Hi", "Html": "<b>hi</b>"},
            },
        )
    )

    with _client() as email:
        tmpl = email.templates.get("welcome")

    assert tmpl.name == "welcome"
    assert tmpl.subject == "Hi"
    assert tmpl.html == "<b>hi</b>"
    assert tmpl.text is None


@respx.mock
def test_list_templates_paginates() -> None:
    respx.get(url__startswith=_BASE).mock(
        return_value=httpx.Response(
            200,
            json={
                "TemplatesMetadata": [
                    {"TemplateName": "a", "CreatedTimestamp": 1_700_000_000},
                    {"TemplateName": "b"},
                ],
                "NextToken": "tok",
            },
        )
    )

    with _client() as email:
        page = email.templates.list(page_size=2)

    assert [t.name for t in page.templates] == ["a", "b"]
    assert page.templates[0].created_at is not None
    assert page.next_token == "tok"


@respx.mock
def test_delete_template_issues_delete() -> None:
    route = respx.delete(f"{_BASE}/old").mock(return_value=httpx.Response(200))

    with _client() as email:
        email.templates.delete("old")

    assert route.called


@respx.mock
def test_send_template_uses_template_content() -> None:
    route = respx.post(_SEND).mock(
        return_value=httpx.Response(200, json={"MessageId": "m"}, headers={"x-amzn-requestid": "r"})
    )

    with _client() as email:
        result = email.send_template(
            template="welcome",
            from_="you@example.com",
            to="user@example.com",
            data={"name": "Sam"},
        )

    assert result.message_id == "m"
    body = json.loads(route.calls.last.request.content)
    assert body["Content"]["Template"]["TemplateName"] == "welcome"
    # TemplateData is a JSON-encoded string, per the SESv2 contract.
    assert json.loads(body["Content"]["Template"]["TemplateData"]) == {"name": "Sam"}
