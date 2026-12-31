"""Typed errors."""
from __future__ import annotations

import json
from typing import Optional


class ApiError(Exception):
    """Any error answer from the API.

    ``code`` is the API's error code, ``status`` the HTTP status (0 when no answer arrived).
    """

    def __init__(self, code: str, message: str, status: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status

    def __repr__(self) -> str:
        return f"{type(self).__name__}(code={self.code!r}, message={self.message!r}, status={self.status!r})"


class AuthenticationError(ApiError):
    """401: the API key is missing, wrong or revoked."""


class RateLimitError(ApiError):
    """429: too many requests. ``retry_after_seconds`` is set when the API names a wait."""

    def __init__(self, code: str, message: str, status: int, retry_after_seconds: Optional[int] = None) -> None:
        super().__init__(code, message, status)
        self.retry_after_seconds = retry_after_seconds


class HeldForPersonError(ApiError):
    """403 ``held_for_person``: this message is kept for a person and cannot be read through the API."""


class WebhookVerificationError(Exception):
    """A webhook request that must not be trusted: bad header, wrong signature, too old, or not an event."""


def error_from_response(status: int, body_text: str, retry_after: Optional[str]) -> ApiError:
    """Builds the typed error for an error answer."""
    code, message = "unknown_error", f"HTTP {status}"
    try:
        error = json.loads(body_text).get("error")
        if isinstance(error, dict):
            if isinstance(error.get("code"), str):
                code = error["code"]
            if isinstance(error.get("message"), str):
                message = error["message"]
    except (ValueError, AttributeError):
        pass  # Not JSON, or not an object: keep the generic code and message.
    if status == 401:
        return AuthenticationError(code, message, status)
    if status == 429:
        wait = retry_after.strip() if retry_after else ""
        return RateLimitError(code, message, status, int(wait) if wait.isdigit() else None)
    if status == 403 and code == "held_for_person":
        return HeldForPersonError(code, message, status)
    return ApiError(code, message, status)
