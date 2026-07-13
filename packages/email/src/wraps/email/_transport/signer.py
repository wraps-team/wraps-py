"""SigV4 request signing.

Pure-ish helper: takes a method/url/headers/body plus a credential snapshot and
returns the fully signed headers ready to hand to httpx. No network I/O happens
here, which is what lets the sync and async clients share one signing path.
"""

from __future__ import annotations

from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

from .credentials import ResolvedCredentials


def sign(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes,
    service: str,
    region: str,
    creds: ResolvedCredentials,
) -> dict[str, str]:
    """Return SigV4-signed headers for the given request.

    The returned dict is the full header set (including Authorization,
    X-Amz-Date, and X-Amz-Security-Token when a session token is present).
    """
    aws_request = AWSRequest(method=method, url=url, data=body, headers=headers)
    botocore_creds = Credentials(
        access_key=creds.access_key,
        secret_key=creds.secret_key,
        token=creds.token,
    )
    SigV4Auth(botocore_creds, service, region).add_auth(aws_request)
    return dict(aws_request.headers)
