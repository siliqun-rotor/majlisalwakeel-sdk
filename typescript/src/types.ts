export interface Address {
  id: string;
  email: string;
  label: string | null;
  createdAt: string;
}

export interface MessageSummary {
  id: string;
  addressId: string;
  fromDomain: string | null;
  /** Only `delivered` messages can be read. */
  status: "delivered" | "held";
  receivedAt: string;
}

export interface MessagePage {
  messages: MessageSummary[];
  /** Pass as `after` to get the next page; `null` when there is nothing more. */
  nextCursor: string | null;
}

export interface Attachment {
  filename: string;
  contentType: string;
  size: number;
}

export interface Message {
  id: string;
  addressId: string;
  from: string;
  to: string[];
  subject: string;
  text: string | null;
  html: string | null;
  receivedAt: string;
  attachments: Attachment[];
}

export interface DraftPreview {
  from: string;
  to: string[];
  subject: string;
  text: string | null;
}

export interface Sent {
  id: string;
  status: "queued";
}

/** A prepared message. Nothing is sent until `confirm()` is called. */
export interface Draft {
  id: string;
  status: "needs_confirmation";
  expiresAt: string;
  /** What would be sent. */
  preview: DraftPreview;
  /** Sends this draft. */
  confirm(): Promise<Sent>;
}

export interface Webhook {
  url: string;
  /** The signing secret. Present only in the answer to `webhook.set()`; store it then. */
  secret?: string;
  events: string[];
}

export type EventType =
  | "message.received"
  | "message.held"
  | "send.delivered"
  | "send.bounced"
  | "send.complained";

/** A webhook event. It carries ids only; read the message with `messages.read(id)`. */
export interface Event {
  id: string;
  type: EventType | (string & {});
  createdAt: string;
  data: {
    messageId?: string;
    addressId?: string;
    sendId?: string;
  };
}

export interface CreateAddressParams {
  /** Your own name for the address (up to 64 characters). */
  label?: string;
}

export interface ListMessagesParams {
  /** The `nextCursor` of the previous page. */
  after?: string;
  /** 1 to 100; the API default is 50. */
  limit?: number;
}

export interface DraftSendParams {
  fromAddressId: string;
  /** One recipient or up to ten. */
  to: string | string[];
  subject: string;
  text?: string;
  html?: string;
  /** The id of a message you are answering. */
  inReplyTo?: string;
}

export interface DraftSendOptions {
  /** Sent as the `Idempotency-Key` header, so a retried call does not prepare a second draft. */
  idempotencyKey?: string;
}
