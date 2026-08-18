"""Shared test setup.

Region and credential resolution both read the environment and ``~/.aws``, so
without this fixture the suite's results would depend on whose machine it runs
on — and the region tests in particular would pass or fail based on the
developer's own ``AWS_REGION``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

_AWS_ENV_VARS = (
    "AWS_REGION",
    "AWS_DEFAULT_REGION",
    "AWS_PROFILE",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_CONFIG_FILE",
    "AWS_SHARED_CREDENTIALS_FILE",
    "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
    "AWS_CONTAINER_CREDENTIALS_FULL_URI",
    "AWS_WEB_IDENTITY_TOKEN_FILE",
    "AWS_ROLE_ARN",
)


@pytest.fixture(autouse=True)
def isolated_aws_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run every test against an empty AWS environment."""
    for var in _AWS_ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    config = tmp_path / "aws-config"
    config.write_text("")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(config))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "aws-credentials"))
    # IMDS is the last link in botocore's chain; no test should wait on it.
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
