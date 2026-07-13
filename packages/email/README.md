# wraps-email

Send email via AWS SES from Python — your AWS account, no vendor lock-in.

Thin wrapper over SES: raw html/text, attachments, SES-stored templates, and
suppression management. Built on `httpx` + `botocore` signing (no `boto3`), so
it stays lightweight and a sync **and** async client share one transport core.

```python
from wraps.email import WrapsEmail

email = WrapsEmail(region="us-east-1")
result = email.send(
    from_="you@yourdomain.com",
    to="user@example.com",
    subject="Hello from Python",
    html="<h1>It works</h1>",
)
print(result.message_id)
```

## Credentials

Resolved via the standard AWS chain (env vars, shared config, SSO, OIDC,
assume-role, IMDS). Override explicitly:

```python
WrapsEmail(credentials={"access_key_id": "...", "secret_access_key": "..."})
WrapsEmail(role_arn="arn:aws:iam::123456789012:role/MyRole")
WrapsEmail(profile="my-profile")
```

## Status

`0.1.0` — early. `send()` is implemented; batch, templates, and suppression are
landing next. See the repo roadmap.

MIT licensed.
