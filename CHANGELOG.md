# Changelog

## 1.0.0

First release of the Majlis al-Wakeel SDKs for TypeScript (`@siliqun-rotor/majlisalwakeel`)
and Python (`majlisalwakeel`).

- Client with `addresses` (list, create, delete), `messages` (list, read), `send` (draft,
  confirm) and `webhook` (set, remove).
- Two-step send: `send.draft` returns a preview and sends nothing; `confirm` sends.
- `verifyWebhook` / `verify_webhook` for the `X-MAW-Signature` header.
- Typed errors: `ApiError`, `AuthenticationError`, `RateLimitError`, `HeldForPersonError`,
  `WebhookVerificationError`.
- No runtime dependencies in either package.
