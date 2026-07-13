"""Account-level SES suppression list — exposed as ``wraps_email.suppression``.

Manages the addresses SES will refuse to send to (bounces/complaints). Always
available on the client; no extra configuration required.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ._transport import ses
from .models import SuppressionEntry, SuppressionListResult, SuppressionReason

if TYPE_CHECKING:
    from .client import WrapsEmail


class WrapsSuppression:
    """Add, remove, look up, and list suppressed addresses."""

    def __init__(self, client: WrapsEmail) -> None:
        self._client = client

    def add(self, email: str, reason: SuppressionReason = "BOUNCE") -> None:
        """Add an address to the suppression list."""
        method, url, headers, body = ses.build_put_suppressed(
            region=self._client.region, email=email, reason=reason
        )
        resp = self._client._request(method, url, headers, body)
        ses.parse_empty(resp.status_code, dict(resp.headers), resp.content)

    def remove(self, email: str) -> None:
        """Remove an address from the suppression list."""
        method, url, headers, body = ses.build_delete_suppressed(
            region=self._client.region, email=email
        )
        resp = self._client._request(method, url, headers, body)
        ses.parse_empty(resp.status_code, dict(resp.headers), resp.content)

    def get(self, email: str) -> SuppressionEntry | None:
        """Look up a suppressed address. Returns ``None`` if not suppressed."""
        method, url, headers, body = ses.build_get_suppressed(
            region=self._client.region, email=email
        )
        resp = self._client._request(method, url, headers, body)
        if resp.status_code == 404:
            return None
        data = ses.parse_get_suppressed(resp.status_code, dict(resp.headers), resp.content)
        return SuppressionEntry.model_validate(data)

    def list(
        self,
        *,
        reason: SuppressionReason | None = None,
        page_size: int | None = None,
        next_token: str | None = None,
    ) -> SuppressionListResult:
        """List suppressed addresses (one page). Filter by ``reason``; paginate
        with ``next_token``."""
        method, url, headers, body = ses.build_list_suppressed(
            region=self._client.region,
            reason=reason,
            page_size=page_size,
            next_token=next_token,
        )
        resp = self._client._request(method, url, headers, body)
        data = ses.parse_list_suppressed(resp.status_code, dict(resp.headers), resp.content)
        return SuppressionListResult(
            entries=[SuppressionEntry.model_validate(e) for e in data["entries"]],
            next_token=data["next_token"],
        )
