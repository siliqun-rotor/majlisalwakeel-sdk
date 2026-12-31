import { ApiError, errorFromResponse } from "./errors.js";
import type {
  Address,
  Attachment,
  CreateAddressParams,
  Draft,
  DraftSendOptions,
  DraftSendParams,
  ListMessagesParams,
  Message,
  MessagePage,
  MessageSummary,
  Sent,
  Webhook,
} from "./types.js";

export const VERSION = "1.0.0";
export const DEFAULT_BASE_URL = "https://app.majlisalwakeel.com";

/** The part of `fetch` this SDK uses. Node 18+ `fetch` fits. */
export type FetchLike = (
  url: string,
  init: { method: string; headers: Record<string, string>; body?: string; signal?: AbortSignal; redirect?: "error" },
) => Promise<{ status: number; headers: { get(name: string): string | null }; text(): Promise<string> }>;

export interface ClientOptions {
  /** Default `https://app.majlisalwakeel.com`. */
  baseUrl?: string;
  /** Per-request time limit in milliseconds. Default 30000. */
  timeoutMs?: number;
  /** A `fetch` to use instead of the global one. */
  fetch?: FetchLike;
}

type Json = Record<string, any>;

interface RequestOptions {
  query?: Record<string, string | number | undefined>;
  body?: Json;
  headers?: Record<string, string>;
}

class Transport {
  constructor(
    private readonly apiKey: string,
    private readonly baseUrl: string,
    private readonly timeoutMs: number,
    private readonly fetchImpl: FetchLike,
  ) {}

  async request(method: string, path: string, options: RequestOptions = {}): Promise<Json | null> {
    let url = this.baseUrl + path;
    const query = Object.entries(options.query ?? {}).filter(([, v]) => v !== undefined);
    if (query.length > 0) {
      url += "?" + query.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&");
    }
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.apiKey}`,
      Accept: "application/json",
      "User-Agent": `majlisalwakeel-typescript/${VERSION}`,
      ...options.headers,
    };
    let body: string | undefined;
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }

    let status: number;
    let text: string;
    let retryAfter: string | null;
    try {
      const response = await this.fetchImpl(url, {
        method,
        headers,
        body,
        signal: AbortSignal.timeout(this.timeoutMs),
        // The API does not redirect; a redirect must never carry the API key to another host.
        redirect: "error",
      });
      status = response.status;
      retryAfter = response.headers.get("retry-after");
      text = await response.text();
    } catch (cause) {
      const reason = cause instanceof Error ? cause.message : String(cause);
      throw new ApiError("connection_error", `the request did not complete: ${reason}`, 0);
    }

    if (status < 200 || status >= 300) throw errorFromResponse(status, text, retryAfter);
    if (status === 204 || text === "") return null;
    try {
      return JSON.parse(text) as Json;
    } catch {
      throw new ApiError("invalid_response", "the API answered with something that is not JSON", status);
    }
  }
}

function expectBody(body: Json | null): Json {
  if (body === null) throw new ApiError("invalid_response", "the API answered with an empty body", 0);
  return body;
}

function toAddress(raw: Json): Address {
  return { id: raw.id, email: raw.email, label: raw.label ?? null, createdAt: raw.created_at };
}

function toSummary(raw: Json): MessageSummary {
  return {
    id: raw.id,
    addressId: raw.address_id,
    fromDomain: raw.from_domain ?? null,
    status: raw.status,
    receivedAt: raw.received_at,
  };
}

function toMessage(raw: Json): Message {
  const attachments: Attachment[] = (raw.attachments ?? []).map((a: Json) => ({
    filename: a.filename,
    contentType: a.content_type,
    size: a.size,
  }));
  return {
    id: raw.id,
    addressId: raw.address_id,
    from: raw.from,
    to: raw.to ?? [],
    subject: raw.subject,
    text: raw.text ?? null,
    html: raw.html ?? null,
    receivedAt: raw.received_at,
    attachments,
  };
}

function toSent(raw: Json): Sent {
  return { id: raw.id, status: raw.status };
}

const segment = (id: string): string => {
  if (typeof id !== "string" || id === "") throw new TypeError("an id is required");
  return encodeURIComponent(id);
};

class Addresses {
  constructor(private readonly transport: Transport) {}

  /** Lists your agent's addresses. */
  async list(): Promise<Address[]> {
    const body = expectBody(await this.transport.request("GET", "/v1/addresses"));
    return (body.addresses ?? []).map(toAddress);
  }

  /** Creates an address. */
  async create(params: CreateAddressParams = {}): Promise<Address> {
    const body: Json = {};
    if (params.label !== undefined) body.label = params.label;
    return toAddress(expectBody(await this.transport.request("POST", "/v1/addresses", { body })));
  }

  /** Stops an address. Mail sent to it afterwards is refused. */
  async delete(addressId: string): Promise<void> {
    await this.transport.request("DELETE", `/v1/addresses/${segment(addressId)}`);
  }
}

class Messages {
  constructor(private readonly transport: Transport) {}

  /**
   * Lists received messages, oldest first after the cursor.
   * New mail arrives by webhook; use this to catch up after a restart.
   */
  async list(params: ListMessagesParams = {}): Promise<MessagePage> {
    const body = expectBody(
      await this.transport.request("GET", "/v1/messages", { query: { after: params.after, limit: params.limit } }),
    );
    return { messages: (body.messages ?? []).map(toSummary), nextCursor: body.next_cursor ?? null };
  }

  /** Reads a delivered message. Throws `HeldForPersonError` for mail kept for a person. */
  async read(messageId: string): Promise<Message> {
    return toMessage(expectBody(await this.transport.request("GET", `/v1/messages/${segment(messageId)}`)));
  }
}

class Send {
  constructor(private readonly transport: Transport) {}

  /** Step 1: prepares a message and returns a draft with a preview. Nothing is sent. */
  async draft(params: DraftSendParams, options: DraftSendOptions = {}): Promise<Draft> {
    const body: Json = {
      from_address_id: params.fromAddressId,
      to: Array.isArray(params.to) ? params.to : [params.to],
      subject: params.subject,
    };
    if (params.text !== undefined) body.text = params.text;
    if (params.html !== undefined) body.html = params.html;
    if (params.inReplyTo !== undefined) body.in_reply_to = params.inReplyTo;
    const headers: Record<string, string> = {};
    if (options.idempotencyKey !== undefined) headers["Idempotency-Key"] = options.idempotencyKey;

    const raw = expectBody(await this.transport.request("POST", "/v1/send", { body, headers }));
    const preview = raw.preview ?? {};
    return {
      id: raw.id,
      status: raw.status,
      expiresAt: raw.expires_at,
      preview: { from: preview.from, to: preview.to ?? [], subject: preview.subject, text: preview.text ?? null },
      confirm: () => this.confirm(raw.id),
    };
  }

  /** Step 2: sends a draft. Delivery results arrive as webhook events. */
  async confirm(draftId: string): Promise<Sent> {
    return toSent(expectBody(await this.transport.request("POST", `/v1/send/${segment(draftId)}/confirm`)));
  }
}

class WebhookResource {
  constructor(private readonly transport: Transport) {}

  /** Sets the HTTPS URL that receives events. The answer carries the signing secret; store it. */
  async set(url: string): Promise<Webhook> {
    const raw = expectBody(await this.transport.request("PUT", "/v1/webhook", { body: { url } }));
    const webhook: Webhook = { url: raw.url, events: raw.events ?? [] };
    if (typeof raw.secret === "string") webhook.secret = raw.secret;
    return webhook;
  }

  /** Stops sending events. */
  async remove(): Promise<void> {
    await this.transport.request("DELETE", "/v1/webhook");
  }
}

export type { Addresses, Messages, Send, WebhookResource };

/** The Majlis al-Wakeel API client. */
export class MajlisAlWakeel {
  readonly addresses: Addresses;
  readonly messages: Messages;
  readonly send: Send;
  readonly webhook: WebhookResource;

  constructor(apiKey: string, options: ClientOptions = {}) {
    if (typeof apiKey !== "string" || apiKey.trim() === "") {
      throw new TypeError("an API key is required");
    }
    const fetchImpl = options.fetch ?? (globalThis.fetch as unknown as FetchLike | undefined);
    if (typeof fetchImpl !== "function") {
      throw new TypeError("no fetch available: use Node 18 or newer, or pass options.fetch");
    }
    const baseUrl = (options.baseUrl ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
    const transport = new Transport(apiKey.trim(), baseUrl, options.timeoutMs ?? 30_000, fetchImpl);
    this.addresses = new Addresses(transport);
    this.messages = new Messages(transport);
    this.send = new Send(transport);
    this.webhook = new WebhookResource(transport);
  }
}
