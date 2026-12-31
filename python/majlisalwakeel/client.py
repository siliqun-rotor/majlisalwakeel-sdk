"""The Majlis al-Wakeel API client. Standard library only."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Union

from .errors import ApiError, error_from_response
from .models import (
    Address,
    Draft,
    Message,
    MessagePage,
    Sent,
    Webhook,
    address_from,
    draft_from,
    message_from,
    sent_from,
    summary_from,
    webhook_from,
)

VERSION = "1.0.0"
DEFAULT_BASE_URL = "https://app.majlisalwakeel.com"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The API does not redirect; a redirect must never carry the API key to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


class _Transport:
    def __init__(self, api_key: str, base_url: str, timeout: float) -> None:
        self._api_key = api_key
        self._base_url = base_url
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        url = self._base_url + path
        pairs = {k: v for k, v in (query or {}).items() if v is not None}
        if pairs:
            url += "?" + urllib.parse.urlencode(pairs)
        all_headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "User-Agent": f"majlisalwakeel-python/{VERSION}",
        }
        all_headers.update(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            all_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=all_headers, method=method)

        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                status = response.status
                text = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            with error:
                text = error.read().decode("utf-8", "replace")
                raise error_from_response(error.code, text, error.headers.get("Retry-After")) from None
        except (urllib.error.URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise ApiError("connection_error", f"the request did not complete: {reason}", 0) from None

        if status == 204 or text == "":
            return None
        try:
            parsed = json.loads(text)
        except ValueError:
            raise ApiError("invalid_response", "the API answered with something that is not JSON", status) from None
        if not isinstance(parsed, dict):
            raise ApiError("invalid_response", "the API answered with something that is not an object", status)
        return parsed


def _expect(body: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if body is None:
        raise ApiError("invalid_response", "the API answered with an empty body", 0)
    return body


def _segment(value: str) -> str:
    if not isinstance(value, str) or value == "":
        raise ValueError("an id is required")
    return urllib.parse.quote(value, safe="")


class Addresses:
    def __init__(self, transport: _Transport) -> None:
        self._transport = transport

    def list(self) -> List[Address]:
        """Lists your agent's addresses."""
        body = _expect(self._transport.request("GET", "/v1/addresses"))
        return [address_from(a) for a in body.get("addresses") or []]

    def create(self, label: Optional[str] = None) -> Address:
        """Creates an address. ``label`` is your own name for it (up to 64 characters)."""
        body: Dict[str, Any] = {}
        if label is not None:
            body["label"] = label
        return address_from(_expect(self._transport.request("POST", "/v1/addresses", body=body)))

    def delete(self, address_id: str) -> None:
        """Stops an address. Mail sent to it afterwards is refused."""
        self._transport.request("DELETE", f"/v1/addresses/{_segment(address_id)}")


class Messages:
    def __init__(self, transport: _Transport) -> None:
        self._transport = transport

    def list(self, after: Optional[str] = None, limit: Optional[int] = None) -> MessagePage:
        """Lists received messages, oldest first after the cursor.

        New mail arrives by webhook; use this to catch up after a restart.
        """
        body = _expect(self._transport.request("GET", "/v1/messages", query={"after": after, "limit": limit}))
        return MessagePage(
            messages=[summary_from(m) for m in body.get("messages") or []],
            next_cursor=body.get("next_cursor"),
        )

    def read(self, message_id: str) -> Message:
        """Reads a delivered message. Raises ``HeldForPersonError`` for mail kept for a person."""
        return message_from(_expect(self._transport.request("GET", f"/v1/messages/{_segment(message_id)}")))


class Send:
    def __init__(self, transport: _Transport) -> None:
        self._transport = transport

    def draft(
        self,
        *,
        from_address_id: str,
        to: Union[str, Sequence[str]],
        subject: str,
        text: Optional[str] = None,
        html: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Draft:
        """Step 1: prepares a message and returns a draft with a preview. Nothing is sent.

        ``idempotency_key`` is sent as the ``Idempotency-Key`` header, so a retried call does
        not prepare a second draft.
        """
        body: Dict[str, Any] = {
            "from_address_id": from_address_id,
            "to": [to] if isinstance(to, str) else list(to),
            "subject": subject,
        }
        if text is not None:
            body["text"] = text
        if html is not None:
            body["html"] = html
        if in_reply_to is not None:
            body["in_reply_to"] = in_reply_to
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key is not None else None
        raw = _expect(self._transport.request("POST", "/v1/send", body=body, headers=headers))
        return draft_from(raw, self.confirm)

    def confirm(self, draft_id: str) -> Sent:
        """Step 2: sends a draft. Delivery results arrive as webhook events."""
        return sent_from(_expect(self._transport.request("POST", f"/v1/send/{_segment(draft_id)}/confirm")))


class WebhookResource:
    def __init__(self, transport: _Transport) -> None:
        self._transport = transport

    def set(self, url: str) -> Webhook:
        """Sets the HTTPS URL that receives events. The answer carries the signing secret; store it."""
        return webhook_from(_expect(self._transport.request("PUT", "/v1/webhook", body={"url": url})))

    def remove(self) -> None:
        """Stops sending events."""
        self._transport.request("DELETE", "/v1/webhook")


class MajlisAlWakeel:
    """The Majlis al-Wakeel API client.

    ``client = MajlisAlWakeel(api_key)``; then ``client.addresses``, ``client.messages``,
    ``client.send`` and ``client.webhook``.
    """

    def __init__(self, api_key: str, *, base_url: str = DEFAULT_BASE_URL, timeout: float = 30.0) -> None:
        if not isinstance(api_key, str) or api_key.strip() == "":
            raise ValueError("an API key is required")
        if not base_url.lower().startswith(("https://", "http://")):
            raise ValueError("base_url must start with https:// or http://")
        transport = _Transport(api_key.strip(), base_url.rstrip("/"), timeout)
        self.addresses = Addresses(transport)
        self.messages = Messages(transport)
        self.send = Send(transport)
        self.webhook = WebhookResource(transport)
