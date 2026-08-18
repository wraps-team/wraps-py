"""AWS region resolution.

Priority, highest first:
    1. ``region=`` passed to the client
    2. ``AWS_REGION``
    3. ``AWS_DEFAULT_REGION``
    4. The active profile's ``region`` (``~/.aws/config``), via botocore
    5. ``us-east-1`` as a last resort

Steps 3 and 4 are botocore's own chain, so we hand those to it. Step 2 is not:
botocore maps its ``region`` config variable to ``AWS_DEFAULT_REGION`` only, so
``AWS_REGION`` — the variable every other AWS tool and our own docs use — would
be ignored if we simply deferred.

We also record *where* the region came from. SES rejects a send to an
unverified address and a send from the wrong region with the same error text,
so naming the source is what lets a caller tell those two apart.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from botocore.exceptions import BotoCoreError
from botocore.session import Session

DEFAULT_REGION = "us-east-1"

_DEFAULT_SOURCE = "the built-in default (nothing configured a region)"


@dataclass(frozen=True)
class ResolvedRegion:
    """A region plus a human-readable note about where it came from."""

    name: str
    source: str
    #: True when nothing supplied a region and the fallback was used. Carried as
    #: data rather than inferred from ``source``, so rewording that
    #: human-readable text cannot silently switch the behaviour that keys off it.
    is_default: bool = False


def resolve_region(explicit: str | None, session: Session) -> ResolvedRegion:
    """Resolve the region to target, in documented priority order."""
    if explicit:
        return ResolvedRegion(explicit, "the region= argument")

    for variable in ("AWS_REGION", "AWS_DEFAULT_REGION"):
        value = os.environ.get(variable)
        if value:
            return ResolvedRegion(value, f"${variable}")

    try:
        from_profile = session.get_config_variable("region")
    except BotoCoreError:
        # A missing/broken profile is reported by credential resolution, which
        # has the actionable message for it. Don't pre-empt it from here.
        from_profile = None

    if from_profile:
        return ResolvedRegion(str(from_profile), "your AWS profile (~/.aws/config)")

    return ResolvedRegion(DEFAULT_REGION, _DEFAULT_SOURCE, is_default=True)
