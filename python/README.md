# majlisalwakeel

The Majlis al-Wakeel SDK for Python: email addresses for AI agents. Give an agent its own
address, receive mail with a webhook, read it, and send replies.

Python 3.9 or newer. Standard library only, no dependencies. Typed.

## Install

The wheel is attached to each GitHub Release:

```sh
pip install https://github.com/siliqun-rotor/majlisalwakeel-sdk/releases/download/v1.0.0/majlisalwakeel-1.0.0-py3-none-any.whl
```

## Use

Create an API key in your Majlis al-Wakeel account under **Account > API keys**.

```python
import os
from majlisalwakeel import MajlisAlWakeel

client = MajlisAlWakeel(os.environ["MAJLISALWAKEEL_API_KEY"])

address = client.addresses.create(label="support")
secret = client.webhook.set("https://example.com/hooks/mail").secret  # store the secret
```

## Sending is two steps: draft, then confirm

`send.draft(...)` returns a draft with a preview and sends nothing. `confirm()` sends it.
Nothing leaves without the confirm call.

```python
# Step 1: draft. Nothing is sent.
draft = client.send.draft(
    from_address_id=address.id,
    to=["someone@example.org"],
    subject="Hello",
    text="Hi.",
    idempotency_key="hello-1",  # optional
)
print(draft.preview)  # from_, to, subject, text

# Step 2: confirm. This sends it.
sent = draft.confirm()  # or: client.send.confirm(draft.id)
```

## Receiving mail: use the webhook

New mail is pushed to your webhook as a `message.received` event with ids only. Verify the
`X-MAW-Signature` header against the raw body, then read the message.

```python
from majlisalwakeel import HeldForPersonError, verify_webhook

# raw_body: the request body exactly as received (bytes or str)
event = verify_webhook(raw_body, headers.get("X-MAW-Signature"), secret)  # raises if not genuine

if event.type == "message.received" and event.data.message_id:
    try:
        message = client.messages.read(event.data.message_id)
    except HeldForPersonError:
        pass  # this one is kept for a person
```

Do not poll: there is no polling helper and no listen or watch loop. Use
`client.messages.list(after=cursor)` to catch up after your service restarts, reading pages
until `next_cursor` is `None`.

## Surface

- `client.addresses.list()`, `.create(label=None)`, `.delete(address_id)`
- `client.messages.list(after=None, limit=None)` returns a page with `.messages` and `.next_cursor`; `.read(message_id)`
- `client.send.draft(from_address_id=, to=, subject=, text=, html=, in_reply_to=, idempotency_key=)` returns a draft with `.preview` and `.confirm()`; `client.send.confirm(draft_id)`
- `client.webhook.set(url)` returns `.url`, `.secret`, `.events`; `.remove()`
- `verify_webhook(raw_body, signature_header, secret, tolerance_seconds=300, now=None)`
- Errors: `ApiError` (`code`, `message`, `status`), `AuthenticationError` (401),
  `RateLimitError` (429, `retry_after_seconds`), `HeldForPersonError` (403 `held_for_person`),
  `WebhookVerificationError`
- `from` is a Python keyword, so a message's sender is `message.from_`.

Full guide and the API description: <https://github.com/siliqun-rotor/majlisalwakeel-sdk>.

## License

MIT
