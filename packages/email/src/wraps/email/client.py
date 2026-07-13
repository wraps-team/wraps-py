"""Synchronous SES email client.

All wire logic lives in ``_transport`` so an async client can share it verbatim.
This class is a thin orchestrator: normalize input -> build -> sign -> httpx ->
parse.
"""

from __future__ import annotations

import httpx

from ._transport import ses
from ._transport.credentials import CredentialResolver
from ._transport.signer import sign
from .errors import ValidationError
from .models import AddressField, EmailAddress, SendEmailParams, SendEmailResult

_DEFAULT_REGION = "us-east-1"


def _normalize(value: object) -> list[str]:
    """Coerce a recipient field into a list of RFC 5322 address strings."""
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    out: list[str] = []
    for item in items:
        if isinstance(item, EmailAddress):
            out.append(item.format())
        elif isinstance(item, str):
            out.append(item)
        else:
            raise ValidationError(f"Invalid address: {item!r}")
    return out


class WrapsEmail:
    """Send email through AWS SES using your own AWS credentials.

    Args:
        region: AWS region (default ``us-east-1``).
        credentials: Static creds dict ``{"access_key_id", "secret_access_key"}``
            (optionally ``session_token``). Omit to use the AWS credential chain.
        role_arn: IAM role to assume (OIDC / cross-account).
        profile: Named AWS profile.
        timeout: Per-request timeout in seconds.

    Example:
        >>> email = WrapsEmail()
        >>> email.send(from_="you@example.com", to="user@example.com",
        ...            subject="Hi", html="<h1>Hello</h1>")
    """

    def __init__(
        self,
        *,
        region: str = _DEFAULT_REGION,
        credentials: dict[str, str] | None = None,
        role_arn: str | None = None,
        role_session_name: str = "wraps-email-session",
        profile: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._region = region
        self._creds = CredentialResolver(
            credentials=credentials,
            role_arn=role_arn,
            role_session_name=role_session_name,
            profile=profile,
            region=region,
        )
        self._http = httpx.Client(timeout=timeout)

    def send(
        self,
        *,
        from_: AddressField,
        to: AddressField,
        subject: str,
        html: str | None = None,
        text: str | None = None,
        cc: AddressField | None = None,
        bcc: AddressField | None = None,
        reply_to: AddressField | None = None,
        configuration_set_name: str | None = None,
        tags: dict[str, str] | None = None,
    ) -> SendEmailResult:
        """Send a single email.

        Args:
            from_: Sender (must be a verified SES identity). Named ``from_``
                because ``from`` is a Python keyword.
            to: Recipient(s) — a string, an :class:`EmailAddress`, or a list.
            subject: Subject line.
            html: HTML body (provide ``html`` and/or ``text``).
            text: Plain-text body.
            cc, bcc, reply_to: Optional recipient lists.
            configuration_set_name: SES configuration set for tracking.
            tags: SES message tags.

        Returns:
            :class:`SendEmailResult` with ``message_id`` and ``request_id``.

        Raises:
            ValidationError: If neither ``html`` nor ``text`` is provided.
            SESError: If the SES API call fails.
        """
        params = SendEmailParams(
            from_=from_,
            to=to,
            subject=subject,
            html=html,
            text=text,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
            configuration_set_name=configuration_set_name,
            tags=tags,
        )

        if params.html is None and params.text is None:
            raise ValidationError("Provide 'html' and/or 'text'.", field="html")

        from_list = _normalize(params.from_)
        method, url, headers, body = ses.build_send_email(
            region=self._region,
            from_address=from_list[0],
            to=_normalize(params.to),
            cc=_normalize(params.cc),
            bcc=_normalize(params.bcc),
            reply_to=_normalize(params.reply_to),
            subject=params.subject,
            html=params.html,
            text=params.text,
            configuration_set_name=params.configuration_set_name,
            tags=params.tags,
        )
        signed = sign(
            method=method,
            url=url,
            headers=headers,
            body=body,
            service=ses.SERVICE,
            region=self._region,
            creds=self._creds.frozen(),
        )
        resp = self._http.request(method, url, headers=signed, content=body)
        result = ses.parse_send_email(resp.status_code, dict(resp.headers), resp.content)
        return SendEmailResult.model_validate(result)

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._http.close()

    def __enter__(self) -> WrapsEmail:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
