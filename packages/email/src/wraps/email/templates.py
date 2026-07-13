"""SES-stored template management — exposed as ``wraps_email.templates``.

Thin CRUD over the SESv2 template API. Rendering is done server-side by SES at
send time via :meth:`WrapsEmail.send_template`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._transport import ses
from .models import Template, TemplateListResult, TemplateMetadata

if TYPE_CHECKING:
    from .client import WrapsEmail


class WrapsTemplates:
    """Create, read, update, delete, and list SES-stored templates."""

    def __init__(self, client: WrapsEmail) -> None:
        self._client = client

    def create(
        self, *, name: str, subject: str, html: str | None = None, text: str | None = None
    ) -> None:
        """Create a new stored template (``html`` and/or ``text``)."""
        method, url, headers, body = ses.build_create_template(
            region=self._client.region, name=name, subject=subject, html=html, text=text
        )
        resp = self._client._request(method, url, headers, body)
        ses.parse_empty(resp.status_code, dict(resp.headers), resp.content)

    def update(
        self, *, name: str, subject: str, html: str | None = None, text: str | None = None
    ) -> None:
        """Replace the content of an existing template."""
        method, url, headers, body = ses.build_update_template(
            region=self._client.region, name=name, subject=subject, html=html, text=text
        )
        resp = self._client._request(method, url, headers, body)
        ses.parse_empty(resp.status_code, dict(resp.headers), resp.content)

    def get(self, name: str) -> Template:
        """Fetch a stored template by name."""
        method, url, headers, body = ses.build_get_template(region=self._client.region, name=name)
        resp = self._client._request(method, url, headers, body)
        data = ses.parse_get_template(resp.status_code, dict(resp.headers), resp.content)
        return Template.model_validate(data)

    def delete(self, name: str) -> None:
        """Delete a stored template by name."""
        method, url, headers, body = ses.build_delete_template(
            region=self._client.region, name=name
        )
        resp = self._client._request(method, url, headers, body)
        ses.parse_empty(resp.status_code, dict(resp.headers), resp.content)

    def list(
        self, *, page_size: int | None = None, next_token: str | None = None
    ) -> TemplateListResult:
        """List stored templates (one page). Pass ``next_token`` to paginate."""
        method, url, headers, body = ses.build_list_templates(
            region=self._client.region, page_size=page_size, next_token=next_token
        )
        resp = self._client._request(method, url, headers, body)
        data = ses.parse_list_templates(resp.status_code, dict(resp.headers), resp.content)
        return TemplateListResult(
            templates=[TemplateMetadata.model_validate(t) for t in data["templates"]],
            next_token=data["next_token"],
        )
