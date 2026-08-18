"""AWS credential resolution.

We lean on ``botocore`` purely for the credential *chain* (env vars, shared
config/credentials, SSO, OIDC/web-identity, assume-role, IMDS) — the hard part —
and do all HTTP ourselves with httpx. This mirrors the JS SDK's credential
priority order exactly.

Priority:
    1. Explicit static credentials (access_key_id / secret_access_key[/token])
    2. Assume-role via ``role_arn`` (STS, refreshable)
    3. Named profile (``profile``)
    4. Default botocore chain (env, shared config, SSO, IMDS, container)

Resolution is lazy: it happens on the first signed request, not in the client
constructor. Constructing a client therefore does no filesystem or network I/O,
and :class:`CredentialsError` surfaces from ``send()`` where callers catch it.
Region is *not* pushed onto the session — see ``region.py``; botocore's own
resolution stays intact.
"""

from __future__ import annotations

from dataclasses import dataclass

from botocore.config import Config
from botocore.credentials import Credentials
from botocore.exceptions import BotoCoreError, ClientError, ProfileNotFound
from botocore.session import Session

from .._version import USER_AGENT
from ..errors import CredentialsError

_CREDENTIAL_OPTIONS = (
    "  - AWS SSO:      aws sso login\n"
    "  - Access keys:  credentials={'access_key_id': ..., 'secret_access_key': ...}\n"
    "  - Env vars:     AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY\n"
    "  - Named profile: profile='my-profile' (or AWS_PROFILE)"
)

_NO_CREDS_MESSAGE = (
    "No AWS credentials found. Provide credentials via any of:\n" + _CREDENTIAL_OPTIONS
)

_STALE_CREDS_MESSAGE = (
    "AWS credentials could not be loaded or refreshed — an SSO session or temporary "
    "token may have expired. Refresh or replace them via any of:\n" + _CREDENTIAL_OPTIONS
)

_PROFILE_SUFFIX = "Provide credentials via any of:\n" + _CREDENTIAL_OPTIONS


@dataclass(frozen=True)
class ResolvedCredentials:
    """A point-in-time credential snapshot used to sign a single request."""

    access_key: str
    secret_key: str
    token: str | None = None


def build_session(profile: str | None) -> Session:
    """Create the botocore session used for credentials and region lookup."""
    return Session(profile=profile)


class CredentialResolver:
    """Resolves and caches a botocore credential object, refreshing per request.

    ``botocore``'s credential objects auto-refresh temporary credentials
    (assume-role / SSO / web-identity) under the hood, so we hold the resolver
    and ask for a fresh frozen snapshot on every signed request.
    """

    def __init__(
        self,
        *,
        session: Session,
        credentials: dict[str, str] | None = None,
        role_arn: str | None = None,
        role_session_name: str = "wraps-email-session",
        region: str | None = None,
    ) -> None:
        self._session = session
        self._explicit = credentials
        self._role_arn = role_arn
        self._role_session_name = role_session_name
        self._region = region
        self._botocore_creds: Credentials | None = None

    def _resolve(self) -> Credentials:
        """Build the credential object once, on first use."""
        if self._botocore_creds is None:
            self._botocore_creds = self._build()
        return self._botocore_creds

    def _build(self) -> Credentials:
        # 1. Explicit static credentials win.
        if self._explicit is not None:
            try:
                return Credentials(
                    access_key=self._explicit["access_key_id"],
                    secret_key=self._explicit["secret_access_key"],
                    token=self._explicit.get("session_token"),
                )
            except KeyError as exc:
                raise CredentialsError(
                    "credentials must include 'access_key_id' and 'secret_access_key'"
                ) from exc

        # 2. Assume-role (refreshable) off whatever the base chain resolves.
        if self._role_arn is not None:
            return self._assume_role(self._role_arn)

        # 3/4. Named profile or default chain.
        resolved = self._session.get_credentials()
        if resolved is None:
            raise CredentialsError(_NO_CREDS_MESSAGE)
        return resolved

    def _assume_role(self, role_arn: str) -> Credentials:
        from botocore.credentials import DeferredRefreshableCredentials

        sts = self._session.create_client(
            "sts",
            region_name=self._region,
            config=Config(user_agent_extra=USER_AGENT),
        )

        def refresh() -> dict[str, object]:
            resp = sts.assume_role(RoleArn=role_arn, RoleSessionName=self._role_session_name)[
                "Credentials"
            ]
            return {
                "access_key": resp["AccessKeyId"],
                "secret_key": resp["SecretAccessKey"],
                "token": resp["SessionToken"],
                "expiry_time": resp["Expiration"].isoformat(),
            }

        return DeferredRefreshableCredentials(refresh, method="sts-assume-role")

    def frozen(self) -> ResolvedCredentials:
        """Return an immutable snapshot for signing one request.

        Every botocore failure below this point — an unreadable profile, an
        expired SSO session, a token that will not refresh — is normalized to
        :class:`CredentialsError` so callers never have to catch botocore's own
        exception types to handle "you need credentials".
        """
        try:
            frozen = self._resolve().get_frozen_credentials()
        except CredentialsError:
            raise
        except ProfileNotFound as exc:
            raise CredentialsError(f"{exc}\n\n{_PROFILE_SUFFIX}") from exc
        except (BotoCoreError, ClientError) as exc:
            raise CredentialsError(f"{_STALE_CREDS_MESSAGE}\n\nAWS reported: {exc}") from exc

        return ResolvedCredentials(
            access_key=frozen.access_key,
            secret_key=frozen.secret_key,
            token=frozen.token,
        )
