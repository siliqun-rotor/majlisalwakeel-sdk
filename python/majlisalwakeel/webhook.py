"""Webhook signature check."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from typing import Optional, Union

from .errors import WebhookVerificationError
from .models import Event, event_from

_DIGITS = re.compile(r"\A[0-9]+\Z")
_HEX64 = re.compile(r"\A[0-9a-fA-F]{64}\Z")


def verify_webhook(
    raw_body: Union[str, bytes, bytearray],
    signature_header: Optional[str],
    secret: str,
    *,
    tolerance_seconds: float = 300,
    now: Optional[float] = None,
) -> Event:
    """Checks the ``X-MAW-Signature`` header of a webhook request and returns the event.

    ``raw_body`` must be the request body exactly as received, before any JSON parsing.
    ``now`` is the current time in unix seconds (default: the system clock).
    Raises ``WebhookVerificationError`` when the header is malformed, the signature does not
    match, the request is older than the tolerance, or the body is not an event.
    """
    if not isinstance(secret, str) or secret == "":
        raise WebhookVerificationError("the webhook secret is empty")
    if not isinstance(signature_header, str) or signature_header == "":
        raise WebhookVerificationError("the signature header is missing")

    timestamp = None
    candidates = []
    for part in signature_header.split(","):
        key, eq, value = part.partition("=")
        if not eq:
            raise WebhookVerificationError("the signature header is malformed")
        key, value = key.strip(), value.strip()
        if key == "t":
            timestamp = value
        elif key == "v1":
            candidates.append(value)
    if timestamp is None or not _DIGITS.match(timestamp) or not candidates:
        raise WebhookVerificationError("the signature header is malformed")
    if not all(_HEX64.match(c) for c in candidates):
        raise WebhookVerificationError("the signature header is malformed")

    body = raw_body.encode("utf-8") if isinstance(raw_body, str) else bytes(raw_body)
    expected = hmac.new(secret.encode("utf-8"), timestamp.encode("ascii") + b"." + body, hashlib.sha256).digest()
    matched = False
    for candidate in candidates:
        # Every candidate is compared in constant time; none ends the loop early.
        if hmac.compare_digest(expected, bytes.fromhex(candidate)):
            matched = True
    if not matched:
        raise WebhookVerificationError("the signature does not match")

    current = time.time() if now is None else float(now)
    if abs(current - int(timestamp)) > tolerance_seconds:
        raise WebhookVerificationError("the request is older than the tolerance")

    try:
        parsed = json.loads(body.decode("utf-8"))
    except ValueError:
        raise WebhookVerificationError("the body is not JSON") from None
    if not isinstance(parsed, dict) or not all(isinstance(parsed.get(k), str) for k in ("id", "type", "created_at")):
        raise WebhookVerificationError("the body is not an event")
    return event_from(parsed)
