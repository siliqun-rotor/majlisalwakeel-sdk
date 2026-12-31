# @siliqun-rotor/majlisalwakeel

The Majlis al-Wakeel SDK for TypeScript and JavaScript: email addresses for AI agents.
Give an agent its own address, receive mail with a webhook, read it, and send replies.

Node 18 or newer. No runtime dependencies. ES modules and CommonJS, with types.

## Install

The package is on GitHub Packages. Point the scope at that registry in your project's
`.npmrc`, sign in to it with a GitHub token that can read packages, then install:

```
@siliqun-rotor:registry=https://npm.pkg.github.com
```

```sh
npm install @siliqun-rotor/majlisalwakeel
```

## Use

Create an API key in your Majlis al-Wakeel account under **Account > API keys**.

```ts
import { MajlisAlWakeel } from "@siliqun-rotor/majlisalwakeel";

const client = new MajlisAlWakeel(process.env.MAJLISALWAKEEL_API_KEY!);

const address = await client.addresses.create({ label: "support" });
const { secret } = await client.webhook.set("https://example.com/hooks/mail"); // store the secret
```

## Sending is two steps: draft, then confirm

`send.draft(...)` returns a draft with a preview and sends nothing. `confirm()` sends it.
Nothing leaves without the confirm call.

```ts
// Step 1: draft. Nothing is sent.
const draft = await client.send.draft(
  { fromAddressId: address.id, to: ["someone@example.org"], subject: "Hello", text: "Hi." },
  { idempotencyKey: "hello-1" }, // optional
);
console.log(draft.preview); // { from, to, subject, text }

// Step 2: confirm. This sends it.
const sent = await draft.confirm(); // or: client.send.confirm(draft.id)
```

## Receiving mail: use the webhook

New mail is pushed to your webhook as a `message.received` event with ids only. Verify the
`X-MAW-Signature` header against the raw body, then read the message.

```ts
import { HeldForPersonError, verifyWebhook } from "@siliqun-rotor/majlisalwakeel";

// rawBody: the request body exactly as received (string or bytes)
const event = verifyWebhook(rawBody, request.headers["x-maw-signature"], secret); // throws if not genuine

if (event.type === "message.received" && event.data.messageId) {
  try {
    const message = await client.messages.read(event.data.messageId);
  } catch (error) {
    if (!(error instanceof HeldForPersonError)) throw error; // this one is kept for a person
  }
}
```

Do not poll: there is no polling helper and no listen or watch loop. Use
`client.messages.list({ after })` to catch up after your service restarts, reading pages
until `nextCursor` is `null`.

## Surface

- `client.addresses.list()`, `.create({ label })`, `.delete(id)`
- `client.messages.list({ after, limit })` returns `{ messages, nextCursor }`; `.read(id)`
- `client.send.draft(params, { idempotencyKey })` returns a draft with `.preview` and `.confirm()`; `client.send.confirm(draftId)`
- `client.webhook.set(url)` returns `{ url, secret, events }`; `.remove()`
- `verifyWebhook(rawBody, signatureHeader, secret, { toleranceSeconds = 300, now })`
- Errors: `ApiError` (`code`, `message`, `status`), `AuthenticationError` (401),
  `RateLimitError` (429, `retryAfterSeconds`), `HeldForPersonError` (403 `held_for_person`),
  `WebhookVerificationError`

Full guide and the API description: <https://github.com/siliqun-rotor/majlisalwakeel-sdk>.

## License

MIT
