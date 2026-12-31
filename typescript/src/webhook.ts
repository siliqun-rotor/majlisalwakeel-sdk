import { createHmac, timingSafeEqual } from "node:crypto";
import { WebhookVerificationError } from "./errors.js";
import type { Event } from "./types.js";

export interface VerifyWebhookOptions {
  /** How old, in seconds, a request may be. Default 300. */
  toleranceSeconds?: number;
  /** The current time, as unix seconds or a Date. Default: the system clock. */
  now?: number | Date;
}

const HEX = /^[0-9a-f]+$/i;

/**
 * Checks the `X-MAW-Signature` header of a webhook request and returns the event.
 *
 * `rawBody` must be the request body exactly as received, before any JSON parsing.
 * Throws `WebhookVerificationError` when the header is malformed, the signature does not
 * match, the request is older than the tolerance, or the body is not an event.
 */
export function verifyWebhook(
  rawBody: string | Uint8Array,
  signatureHeader: string | null | undefined,
  secret: string,
  options: VerifyWebhookOptions = {},
): Event {
  if (typeof secret !== "string" || secret === "") {
    throw new WebhookVerificationError("the webhook secret is empty");
  }
  if (typeof signatureHeader !== "string" || signatureHeader === "") {
    throw new WebhookVerificationError("the signature header is missing");
  }
  const tolerance = options.toleranceSeconds ?? 300;
  const now =
    options.now instanceof Date ? options.now.getTime() / 1000 : (options.now ?? Date.now() / 1000);

  let timestamp: string | undefined;
  const candidates: string[] = [];
  for (const part of signatureHeader.split(",")) {
    const eq = part.indexOf("=");
    if (eq < 0) throw new WebhookVerificationError("the signature header is malformed");
    const key = part.slice(0, eq).trim();
    const value = part.slice(eq + 1).trim();
    if (key === "t") timestamp = value;
    else if (key === "v1") candidates.push(value);
  }
  if (timestamp === undefined || !/^\d+$/.test(timestamp) || candidates.length === 0) {
    throw new WebhookVerificationError("the signature header is malformed");
  }
  if (!candidates.every((c) => c.length === 64 && HEX.test(c))) {
    throw new WebhookVerificationError("the signature header is malformed");
  }

  const body = typeof rawBody === "string" ? Buffer.from(rawBody, "utf8") : Buffer.from(rawBody);
  const expected = createHmac("sha256", secret)
    .update(Buffer.from(`${timestamp}.`, "utf8"))
    .update(body)
    .digest();
  let matched = false;
  for (const candidate of candidates) {
    // Every candidate is compared in constant time; none ends the loop early.
    if (timingSafeEqual(expected, Buffer.from(candidate, "hex"))) matched = true;
  }
  if (!matched) throw new WebhookVerificationError("the signature does not match");

  if (Math.abs(now - Number(timestamp)) > tolerance) {
    throw new WebhookVerificationError("the request is older than the tolerance");
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(body.toString("utf8"));
  } catch {
    throw new WebhookVerificationError("the body is not JSON");
  }
  const raw = parsed as Record<string, unknown> | null;
  if (
    raw === null ||
    typeof raw !== "object" ||
    typeof raw.id !== "string" ||
    typeof raw.type !== "string" ||
    typeof raw.created_at !== "string"
  ) {
    throw new WebhookVerificationError("the body is not an event");
  }
  const data = (raw.data !== null && typeof raw.data === "object" ? raw.data : {}) as Record<string, unknown>;
  const event: Event = { id: raw.id, type: raw.type, createdAt: raw.created_at, data: {} };
  if (typeof data.message_id === "string") event.data.messageId = data.message_id;
  if (typeof data.address_id === "string") event.data.addressId = data.address_id;
  if (typeof data.send_id === "string") event.data.sendId = data.send_id;
  return event;
}
