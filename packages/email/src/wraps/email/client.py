"""Synchronous SES email client.

All wire logic lives in ``_transport`` so an async client can share it verbatim.
This class is a thin orchestrator: normalize input -> build -> sign -> httpx ->
parse.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor

import httpx

from ._transport import mime, sandbox, ses
from ._transport.credentials import CredentialResolver, build_session
from ._transport.region import resolve_region
from ._transport.signer import sign
from ._version import USER_AGENT
from .errors import SESError, ValidationError, WrapsEmailError
from .models import (
    AddressField,
    Attachment,
    BatchEntryResult,
    EmailAddress,
    SendBatchResult,
    SendEmailParams,
    SendEmailResult,
)
from .suppression import WrapsSuppression
from .templates import WrapsTemplates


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
        region: AWS region. Omit to resolve it the way every other AWS tool
            does: ``AWS_REGION``, then ``AWS_DEFAULT_REGION``, then the active
            profile's region, then ``us-east-1`` as a last resort.
        credentials: Static creds dict ``{"access_key_id", "secret_access_key"}``
            (optionally ``session_token``). Omit to use the AWS credential chain.
        role_arn: IAM role to assume (OIDC / cross-account).
        profile: Named AWS profile.
        timeout: Per-request timeout in seconds.

    Credentials are resolved on the first request, not here, so constructing a
    client does no I/O and :class:`CredentialsError` surfaces from
    :meth:`send`.

    Example:
        >>> email = WrapsEmail()
        >>> email.send(from_="you@example.com", to="user@example.com",
        ...            subject="Hi", html="<h1>Hello</h1>")
    """

    def __init__(
        self,
        *,
        region: str | None = None,
        credentials: dict[str, str] | None = None,
        role_arn: str | None = None,
        role_session_name: str = "wraps-email-session",
        profile: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        session = build_session(profile)
        self._resolved_region = resolve_region(region, session)
        self._region = self._resolved_region.name
        self._creds = CredentialResolver(
            session=session,
            credentials=credentials,
            role_arn=role_arn,
            role_session_name=role_session_name,
            region=self._region,
        )
        # Identifies Wraps-originated traffic in the customer's SES logs. The
        # header carries the SDK name and version and nothing else; SigV4 never
        # signs user-agent, so setting it here cannot invalidate a signature.
        self._http = httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT})
        self.templates = WrapsTemplates(self)
        self.suppression = WrapsSuppression(self)

    @property
    def region(self) -> str:
        """The AWS region this client targets."""
        return self._region

    @property
    def region_source(self) -> str:
        """Where :attr:`region` came from — the argument, an env var, the
        profile, or the built-in default. Useful when a send is rejected as
        "not verified", which is what a region mismatch looks like."""
        return self._resolved_region.source

    def _parse_send_response(self, resp: httpx.Response) -> SendEmailResult:
        """Parse a send response, upgrading an unverified-recipient rejection
        into the actionable :class:`SandboxError`."""
        try:
            result = ses.parse_send_email(resp.status_code, dict(resp.headers), resp.content)
        except SESError as exc:
            wrapped = sandbox.wrap_send_error(exc, region=self._resolved_region)
            if wrapped is exc:
                raise
            raise wrapped from exc
        return SendEmailResult.model_validate(result)

    def _request(
        self, method: str, url: str, headers: dict[str, str], body: bytes
    ) -> httpx.Response:
        """Sign a request with SigV4 and send it. Shared by all operations."""
        signed = sign(
            method=method,
            url=url,
            headers=headers,
            body=body,
            service=ses.SERVICE,
            region=self._region,
            creds=self._creds.frozen(),
        )
        return self._http.request(method, url, headers=signed, content=body)

    def send(
        self,
        *,
        from_: AddressField,
        to: AddressField,
        subject: str,
        html: str | None = None,
        text: str | None = None,
        attachments: list[Attachment] | None = None,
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
            attachments: Files to attach. Triggers a raw-MIME send.
            cc, bcc, reply_to: Optional recipient lists.
            configuration_set_name: SES configuration set for tracking.
            tags: SES message tags.

        Returns:
            :class:`SendEmailResult` with ``message_id`` and ``request_id``.

        Raises:
            ValidationError: If neither ``html`` nor ``text`` is provided.
            CredentialsError: If no AWS credentials could be resolved.
            SandboxError: If SES rejects the recipient as unverified — the SES
                sandbox, or an identity verified in a different region.
            SESError: If the SES API call fails for any other reason.
        """
        params = SendEmailParams(
            from_=from_,
            to=to,
            subject=subject,
            html=html,
            text=text,
            attachments=attachments,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
            configuration_set_name=configuration_set_name,
            tags=tags,
        )
        return self._send_params(params)

    def send_template(
        self,
        *,
        template: str,
        from_: AddressField,
        to: AddressField,
        data: dict[str, object] | None = None,
        cc: AddressField | None = None,
        bcc: AddressField | None = None,
        reply_to: AddressField | None = None,
        configuration_set_name: str | None = None,
        tags: dict[str, str] | None = None,
    ) -> SendEmailResult:
        """Send an email rendered from a SES-stored template.

        Args:
            template: Name of the stored template (see :attr:`templates`).
            from_: Sender (verified SES identity).
            to: Recipient(s).
            data: Replacement variables substituted into the template by SES.
            cc, bcc, reply_to: Optional recipient lists.
            configuration_set_name: SES configuration set for tracking.
            tags: SES message tags.

        Returns:
            :class:`SendEmailResult` with ``message_id`` and ``request_id``.

        Raises:
            CredentialsError: If no AWS credentials could be resolved.
            SandboxError: If SES rejects the recipient as unverified.
            SESError: If the SES API call fails for any other reason.
        """
        method, url, headers, body = ses.build_send_templated_email(
            region=self._region,
            from_address=_normalize(from_)[0],
            to=_normalize(to),
            cc=_normalize(cc),
            bcc=_normalize(bcc),
            reply_to=_normalize(reply_to),
            template_name=template,
            template_data=dict(data or {}),
            configuration_set_name=configuration_set_name,
            tags=tags,
        )
        resp = self._request(method, url, headers, body)
        return self._parse_send_response(resp)

    def send_batch(
        self,
        entries: Sequence[SendEmailParams | Mapping[str, object]],
        *,
        max_concurrency: int = 10,
    ) -> SendBatchResult:
        """Send many independent emails concurrently.

        Each entry is a :class:`SendEmailParams` or an equivalent mapping. Unlike
        SES bulk-template sends, these are fully independent messages (distinct
        senders, subjects, bodies). A failed entry does not abort the batch.

        Args:
            entries: The messages to send.
            max_concurrency: Maximum in-flight requests (default 10).

        Returns:
            :class:`SendBatchResult` with per-entry outcomes (aligned to input
            order) plus success/failure counts. Does not raise on partial send
            failure; a malformed entry raises before anything is sent.
        """
        # Fail-fast on malformed input — nothing is sent if any entry is invalid.
        params = [
            e if isinstance(e, SendEmailParams) else SendEmailParams.model_validate(e)
            for e in entries
        ]

        workers = max(1, min(max_concurrency, len(params) or 1))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            # pool.map preserves order, so results stay aligned to input.
            results = list(pool.map(self._send_entry_result, enumerate(params)))

        success = sum(1 for r in results if r.success)
        return SendBatchResult(
            results=results,
            success_count=success,
            failure_count=len(results) - success,
        )

    def _send_entry_result(self, indexed: tuple[int, SendEmailParams]) -> BatchEntryResult:
        """Send one validated entry, turning any WrapsEmailError into a failed result."""
        index, params = indexed
        try:
            result = self._send_params(params)
        except WrapsEmailError as exc:
            return BatchEntryResult(
                index=index,
                success=False,
                error=str(exc),
                error_code=getattr(exc, "code", None),
            )
        return BatchEntryResult(
            index=index,
            success=True,
            message_id=result.message_id,
            request_id=result.request_id,
        )

    def _send_params(self, params: SendEmailParams) -> SendEmailResult:
        """Shared single-send core: validate -> build -> sign -> send -> parse.

        Attachments force a raw-MIME send; otherwise the lighter Simple content
        path is used.
        """
        if params.html is None and params.text is None:
            raise ValidationError("Provide 'html' and/or 'text'.", field="html")

        from_address = _normalize(params.from_)[0]
        to = _normalize(params.to)
        cc = _normalize(params.cc)
        bcc = _normalize(params.bcc)
        reply_to = _normalize(params.reply_to)

        if params.attachments:
            raw = mime.build_mime(
                from_address=from_address,
                to=to,
                cc=cc,
                reply_to=reply_to,
                subject=params.subject,
                html=params.html,
                text=params.text,
                attachments=params.attachments,
            )
            method, url, headers, body = ses.build_send_raw_email(
                region=self._region,
                from_address=from_address,
                to=to,
                cc=cc,
                bcc=bcc,
                raw_message=raw,
                configuration_set_name=params.configuration_set_name,
                tags=params.tags,
            )
        else:
            method, url, headers, body = ses.build_send_email(
                region=self._region,
                from_address=from_address,
                to=to,
                cc=cc,
                bcc=bcc,
                reply_to=reply_to,
                subject=params.subject,
                html=params.html,
                text=params.text,
                configuration_set_name=params.configuration_set_name,
                tags=params.tags,
            )

        resp = self._request(method, url, headers, body)
        return self._parse_send_response(resp)

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._http.close()

    def __enter__(self) -> WrapsEmail:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
