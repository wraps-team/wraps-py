"""Package version and the AWS user-agent tag built from it.

The version comes from installed package metadata rather than a literal so it
can never drift from what was actually published. ``USER_AGENT`` is sent on
every SES request so Wraps-originated traffic is distinguishable from anything
else calling SES in the same AWS account — it carries no user or usage data.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

try:
    VERSION = version("wraps-email")
except PackageNotFoundError:  # running from a source tree that was never installed
    VERSION = "0.0.0+unknown"

USER_AGENT = f"wraps-email-py/{VERSION}"
