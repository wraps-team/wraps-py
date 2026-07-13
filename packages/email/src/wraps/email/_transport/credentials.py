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
"""

from __future__ import annotations

from dataclasses import dataclass

from botocore.credentials import Credentials
from botocore.session import Session


@dataclass(frozen=True)
class ResolvedCredentials:
    """A point-in-time credential snapshot used to sign a single request."""

    access_key: str
    secret_key: str
    token: str | None = None


class CredentialsError(Exception):
    """No usable AWS credentials could be resolved.

    The message intentionally does not rank or prescribe an auth method — it
    lists every option equally (SSO, access keys, env vars, AWS_PROFILE).
    """


_NO_CREDS_MESSAGE = (
    "No AWS credentials found. Provide credentials via any of:\n"
    "  - AWS SSO:      aws sso login\n"
    "  - Access keys:  credentials={'access_key_id': ..., 'secret_access_key': ...}\n"
    "  - Env vars:     AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY\n"
    "  - Named profile: profile='my-profile' (or AWS_PROFILE)"
)


class CredentialResolver:
    """Resolves and caches a botocore credential object, refreshing per request.

    ``botocore``'s credential objects auto-refresh temporary credentials
    (assume-role / SSO / web-identity) under the hood, so we hold the resolver
    and ask for a fresh frozen snapshot on every signed request.
    """

    def __init__(
        self,
        *,
        credentials: dict[str, str] | None = None,
        role_arn: str | None = None,
        role_session_name: str = "wraps-email-session",
        profile: str | None = None,
        region: str | None = None,
    ) -> None:
        self._region = region
        self._botocore_creds = self._build(
            credentials=credentials,
            role_arn=role_arn,
            role_session_name=role_session_name,
            profile=profile,
            region=region,
        )

    def _build(
        self,
        *,
        credentials: dict[str, str] | None,
        role_arn: str | None,
        role_session_name: str,
        profile: str | None,
        region: str | None,
    ) -> Credentials:
        # 1. Explicit static credentials win.
        if credentials is not None:
            try:
                return Credentials(
                    access_key=credentials["access_key_id"],
                    secret_key=credentials["secret_access_key"],
                    token=credentials.get("session_token"),
                )
            except KeyError as exc:
                raise CredentialsError(
                    "credentials must include 'access_key_id' and 'secret_access_key'"
                ) from exc

        session = Session(profile=profile)
        if region:
            session.set_config_variable("region", region)

        # 2. Assume-role (refreshable) off whatever the base chain resolves.
        if role_arn is not None:
            return self._assume_role(session, role_arn, role_session_name, region)

        # 3/4. Named profile or default chain.
        resolved = session.get_credentials()
        if resolved is None:
            raise CredentialsError(_NO_CREDS_MESSAGE)
        return resolved

    def _assume_role(
        self,
        session: Session,
        role_arn: str,
        role_session_name: str,
        region: str | None,
    ) -> Credentials:
        from botocore.credentials import DeferredRefreshableCredentials

        sts = session.create_client("sts", region_name=region)

        def refresh() -> dict[str, object]:
            resp = sts.assume_role(RoleArn=role_arn, RoleSessionName=role_session_name)[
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
        """Return an immutable snapshot for signing one request."""
        frozen = self._botocore_creds.get_frozen_credentials()
        return ResolvedCredentials(
            access_key=frozen.access_key,
            secret_key=frozen.secret_key,
            token=frozen.token,
        )
