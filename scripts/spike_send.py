"""Transport spike: prove httpx + botocore SigV4 sends a real SES email.

Usage:
    uv run python scripts/spike_send.py FROM TO
    uv run python scripts/spike_send.py jarod@wraps.dev stewartjarod@gmail.com
"""

from __future__ import annotations

import sys

from wraps.email import SESError, WrapsEmail


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    from_addr, to_addr = sys.argv[1], sys.argv[2]

    with WrapsEmail(region="us-east-1") as email:
        try:
            result = email.send(
                from_=from_addr,
                to=to_addr,
                subject="wraps-py transport spike",
                html="<h1>It works</h1><p>Sent via httpx + botocore SigV4.</p>",
                text="It works. Sent via httpx + botocore SigV4.",
            )
        except SESError as exc:
            print(f"SES error [{exc.code}] {exc}  (request_id={exc.request_id})")
            return 1

    print(f"Sent. messageId={result.message_id} requestId={result.request_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
