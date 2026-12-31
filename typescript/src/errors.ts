/** Any error answer from the API. `code` is the API's error code, `status` the HTTP status (0 when no answer arrived). */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = new.target.name;
    this.code = code;
    this.status = status;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** 401: the API key is missing, wrong or revoked. */
export class AuthenticationError extends ApiError {}

/** 429: too many requests. `retryAfterSeconds` is set when the API names a wait. */
export class RateLimitError extends ApiError {
  readonly retryAfterSeconds: number | null;

  constructor(code: string, message: string, status: number, retryAfterSeconds: number | null = null) {
    super(code, message, status);
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

/** 403 `held_for_person`: this message is kept for a person and cannot be read through the API. */
export class HeldForPersonError extends ApiError {}

/** A webhook request that must not be trusted: bad header, wrong signature, too old, or not an event. */
export class WebhookVerificationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "WebhookVerificationError";
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** Builds the typed error for an error answer. */
export function errorFromResponse(status: number, bodyText: string, retryAfter: string | null): ApiError {
  let code = "unknown_error";
  let message = `HTTP ${status}`;
  try {
    const parsed: unknown = JSON.parse(bodyText);
    const error = (parsed as { error?: { code?: unknown; message?: unknown } } | null)?.error;
    if (error && typeof error.code === "string") code = error.code;
    if (error && typeof error.message === "string") message = error.message;
  } catch {
    // Not JSON: keep the generic code and message.
  }
  if (status === 401) return new AuthenticationError(code, message, status);
  if (status === 429) {
    const seconds = retryAfter !== null && /^\d+$/.test(retryAfter.trim()) ? Number(retryAfter.trim()) : null;
    return new RateLimitError(code, message, status, seconds);
  }
  if (status === 403 && code === "held_for_person") return new HeldForPersonError(code, message, status);
  return new ApiError(code, message, status);
}
