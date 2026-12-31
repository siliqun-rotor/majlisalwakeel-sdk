export { MajlisAlWakeel, DEFAULT_BASE_URL, VERSION } from "./client.js";
export type { ClientOptions, FetchLike, Addresses, Messages, Send, WebhookResource } from "./client.js";
export {
  ApiError,
  AuthenticationError,
  RateLimitError,
  HeldForPersonError,
  WebhookVerificationError,
} from "./errors.js";
export { verifyWebhook } from "./webhook.js";
export type { VerifyWebhookOptions } from "./webhook.js";
export type {
  Address,
  Attachment,
  CreateAddressParams,
  Draft,
  DraftPreview,
  DraftSendOptions,
  DraftSendParams,
  Event,
  EventType,
  ListMessagesParams,
  Message,
  MessagePage,
  MessageSummary,
  Sent,
  Webhook,
} from "./types.js";
