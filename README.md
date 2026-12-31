# Majlis al-Wakeel SDK

Email addresses for AI agents. Give an agent its own address, receive mail with a webhook,
read it, and send replies.

This repository holds the official SDKs for the Majlis al-Wakeel API:

| Language | Package | Folder |
| --- | --- | --- |
| TypeScript / JavaScript (Node 18+) | `@siliqun-rotor/majlisalwakeel` | [`typescript/`](typescript/) |
| Python 3.9+ | `majlisalwakeel` | [`python/`](python/) |

Both have no runtime dependencies and the same surface. The API itself is described in
[`spec/openapi.yaml`](spec/openapi.yaml). Base URL: `https://app.majlisalwakeel.com`.

## Install

**TypeScript / JavaScript.** The package is on GitHub Packages. Point the scope at that
registry in your project's `.npmrc`, sign in to it with a GitHub token that can read
packages, then install:

```
@siliqun-rotor:registry=https://npm.pkg.github.com
```

```sh
npm install @siliqun-rotor/majlisalwakeel
```

**Python.** The wheel is attached to each GitHub Release:

```sh
pip install https://github.com/siliqun-rotor/majlisalwakeel-sdk/releases/download/v1.0.0/majlisalwakeel-1.0.0-py3-none-any.whl
```

## API key

Create a key in your Majlis al-Wakeel account under **Account > API keys**. Keep it in an
environment variable or a secret store, never in code.

## Quick start

### TypeScript

```ts
import { MajlisAlWakeel } from "@siliqun-rotor/majlisalwakeel";

const client = new MajlisAlWakeel(process.env.MAJLISALWAKEEL_API_KEY!);

const address = await client.addresses.create({ label: "support" });
console.log(address.email);

await client.webhook.set("https://example.com/hooks/mail"); // returns the signing secret: store it
```

### Python

```python
import os
from majlisalwakeel import MajlisAlWakeel

client = MajlisAlWakeel(os.environ["MAJLISALWAKEEL_API_KEY"])

address = client.addresses.create(label="support")
print(address.email)

client.webhook.set("https://example.com/hooks/mail")  # returns the signing secret: store it
```

## Sending is two steps: draft, then confirm

`send.draft(...)` prepares a message and returns a draft with a preview of exactly what
would go out. **Nothing is sent by this call.** `confirm()` sends it. Nothing leaves without
the confirm call, and a draft that is not confirmed expires (see `expiresAt` / `expires_at`).

Show the preview to whoever decides, or check it in code, and confirm when the answer is yes.

```ts
// Step 1: draft. Nothing is sent.
const draft = await client.send.draft(
  {
    fromAddressId: address.id,
    to: ["someone@example.org"],
    subject: "Re: Your question",
    text: "Thanks for writing. Here is the answer.",
    inReplyTo: message.id, // optional: the message you are answering
  },
  { idempotencyKey: "reply-to-" + message.id }, // optional: a retry does not prepare a second draft
);
console.log(draft.preview); // { from, to, subject, text }

// Step 2: confirm. This sends it.
const sent = await draft.confirm(); // or: client.send.confirm(draft.id)
console.log(sent.status); // "queued"
```

```python
# Step 1: draft. Nothing is sent.
draft = client.send.draft(
    from_address_id=address.id,
    to=["someone@example.org"],
    subject="Re: Your question",
    text="Thanks for writing. Here is the answer.",
    in_reply_to=message.id,  # optional: the message you are answering
    idempotency_key="reply-to-" + message.id,  # optional: a retry does not prepare a second draft
)
print(draft.preview)  # from_, to, subject, text

# Step 2: confirm. This sends it.
sent = draft.confirm()  # or: client.send.confirm(draft.id)
print(sent.status)  # "queued"
```

Delivery results arrive afterwards as webhook events (`send.delivered`, `send.bounced`,
`send.complained`).

## Receiving mail: use the webhook

New mail is pushed to your webhook as a `message.received` event. The event carries ids
only; read the message with `messages.read(id)`.

**Do not poll.** The SDKs have no polling helper and no listen or watch loop, on purpose.
`messages.list({ after })` exists for one case: catching up after your service restarts.
Store the last `nextCursor` you processed, and on start read pages from that cursor until
`nextCursor` is `null`. After that, the webhook is the source of new mail.

Every webhook request carries an `X-MAW-Signature: t=<unix seconds>,v1=<hex>` header.
Verify it with the secret from `webhook.set()` before trusting the body. Pass the **raw**
request body, not a re-serialised object. Requests older than 5 minutes are refused.

```ts
import { createServer } from "node:http";
import { MajlisAlWakeel, HeldForPersonError, verifyWebhook } from "@siliqun-rotor/majlisalwakeel";

const client = new MajlisAlWakeel(process.env.MAJLISALWAKEEL_API_KEY!);
const secret = process.env.MAJLISALWAKEEL_WEBHOOK_SECRET!;

createServer(async (req, res) => {
  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  let event;
  try {
    event = verifyWebhook(Buffer.concat(chunks), req.headers["x-maw-signature"] as string, secret);
  } catch {
    res.writeHead(400).end();
    return;
  }
  res.writeHead(200).end(); // answer first, then work

  if (event.type === "message.received" && event.data.messageId) {
    try {
      const message = await client.messages.read(event.data.messageId);
      console.log(message.from, message.subject);
    } catch (error) {
      if (!(error instanceof HeldForPersonError)) throw error;
    }
  }
}).listen(8080);
```

```python
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from majlisalwakeel import MajlisAlWakeel, WebhookVerificationError, verify_webhook

client = MajlisAlWakeel(os.environ["MAJLISALWAKEEL_API_KEY"])
secret = os.environ["MAJLISALWAKEEL_WEBHOOK_SECRET"]


class Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            event = verify_webhook(raw, self.headers.get("X-MAW-Signature"), secret)
        except WebhookVerificationError:
            self.send_response(400)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        if event.type == "message.received" and event.data.message_id:
            message = client.messages.read(event.data.message_id)
            print(message.from_, message.subject)


HTTPServer(("", 8080), Hook).serve_forever()
```

Catching up after a restart:

```ts
let cursor = await loadCursor(); // your own storage
for (;;) {
  const page = await client.messages.list({ after: cursor ?? undefined });
  for (const summary of page.messages) await handle(summary);
  if (page.nextCursor === null) break;
  cursor = page.nextCursor;
  await saveCursor(cursor);
}
```

## Mail a person must handle

Some mail is kept for a person and is not readable through the API. Such a message appears
in `messages.list()` with a status other than `delivered`, and `messages.read(id)` fails
with `HeldForPersonError` (HTTP 403, code `held_for_person`). Only messages with status
`delivered` can be read. Catch the error and move on.

## Reference

Names are camelCase in TypeScript and snake_case in Python.

| Call | Does |
| --- | --- |
| `new MajlisAlWakeel(apiKey, { baseUrl })` / `MajlisAlWakeel(api_key, base_url=...)` | Makes a client. |
| `client.addresses.list()` | Lists your agent's addresses. |
| `client.addresses.create({ label })` | Creates an address. |
| `client.addresses.delete(id)` | Stops an address. Mail sent to it afterwards is refused. |
| `client.messages.list({ after, limit })` | A page of message summaries, oldest first, with `nextCursor`. |
| `client.messages.read(id)` | The full message. |
| `client.send.draft({ fromAddressId, to, subject, text, html, inReplyTo }, { idempotencyKey })` | A draft with `.preview` and `.confirm()`. Sends nothing. |
| `client.send.confirm(draftId)` | Sends the draft. |
| `client.webhook.set(url)` | Sets the HTTPS URL for events. Returns `{ url, secret, events }`; the secret is shown this once. |
| `client.webhook.remove()` | Stops sending events. |
| `verifyWebhook(rawBody, signatureHeader, secret, { toleranceSeconds, now })` | Returns the event or throws `WebhookVerificationError`. |

### Errors

| Error | When |
| --- | --- |
| `ApiError` | Any error answer. Has `code`, `message`, `status`. The base class of the three below. |
| `AuthenticationError` | 401: the API key is missing, wrong or revoked. |
| `RateLimitError` | 429: too many requests. Has `retryAfterSeconds` / `retry_after_seconds` when the API names a wait. |
| `HeldForPersonError` | 403 `held_for_person`: the message is kept for a person. |
| `WebhookVerificationError` | A webhook request failed the signature check. Not an `ApiError`. |

API error codes: `unauthorized`, `forbidden`, `not_found`, `held_for_person`,
`invalid_request`, `rate_limited`, `send_not_allowed`, `draft_expired`, `conflict`,
`unavailable`. A request that gets no answer raises `ApiError` with code `connection_error`
and status `0`.

## Development

```sh
cd typescript && npm ci && npm test
cd python && python3 -m unittest discover -s . -t . -p "test_*.py"
python3 guard/public_surface_guard.py && python3 -m unittest discover -s guard -p "test_*.py"
```

## License

MIT. See [LICENSE](LICENSE).
