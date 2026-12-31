"""The objects the client returns. Field names follow the API; ``from`` is ``from_`` (a Python keyword)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


@dataclass(frozen=True)
class Address:
    id: str
    email: str
    label: Optional[str]
    created_at: str


@dataclass(frozen=True)
class MessageSummary:
    id: str
    address_id: str
    from_domain: Optional[str]
    status: str  # "delivered" or "held"; only delivered messages can be read
    received_at: str


@dataclass(frozen=True)
class MessagePage:
    messages: List[MessageSummary]
    next_cursor: Optional[str]  # pass as ``after`` for the next page; None when there is nothing more


@dataclass(frozen=True)
class Attachment:
    filename: str
    content_type: str
    size: int


@dataclass(frozen=True)
class Message:
    id: str
    address_id: str
    from_: str
    to: List[str]
    subject: str
    text: Optional[str]
    html: Optional[str]
    received_at: str
    attachments: List[Attachment] = field(default_factory=list)


@dataclass(frozen=True)
class DraftPreview:
    from_: str
    to: List[str]
    subject: str
    text: Optional[str]


@dataclass(frozen=True)
class Sent:
    id: str
    status: str  # "queued"


@dataclass(frozen=True)
class Draft:
    """A prepared message. Nothing is sent until ``confirm()`` is called."""

    id: str
    status: str  # "needs_confirmation"
    expires_at: str
    preview: DraftPreview
    _confirm: Callable[[str], Sent] = field(repr=False, compare=False)

    def confirm(self) -> Sent:
        """Sends this draft."""
        return self._confirm(self.id)


@dataclass(frozen=True)
class Webhook:
    url: str
    events: List[str]
    secret: Optional[str] = None  # present only in the answer to ``webhook.set()``; store it then


@dataclass(frozen=True)
class EventData:
    message_id: Optional[str] = None
    address_id: Optional[str] = None
    send_id: Optional[str] = None


@dataclass(frozen=True)
class Event:
    """A webhook event. It carries ids only; read the message with ``messages.read(id)``."""

    id: str
    type: str
    created_at: str
    data: EventData


def _text(value: Any) -> Optional[str]:
    return value if isinstance(value, str) else None


def address_from(raw: Dict[str, Any]) -> Address:
    return Address(id=raw["id"], email=raw["email"], label=raw.get("label"), created_at=raw["created_at"])


def summary_from(raw: Dict[str, Any]) -> MessageSummary:
    return MessageSummary(
        id=raw["id"],
        address_id=raw["address_id"],
        from_domain=raw.get("from_domain"),
        status=raw["status"],
        received_at=raw["received_at"],
    )


def message_from(raw: Dict[str, Any]) -> Message:
    return Message(
        id=raw["id"],
        address_id=raw["address_id"],
        from_=raw["from"],
        to=list(raw.get("to") or []),
        subject=raw["subject"],
        text=raw.get("text"),
        html=raw.get("html"),
        received_at=raw["received_at"],
        attachments=[
            Attachment(filename=a["filename"], content_type=a["content_type"], size=a["size"])
            for a in raw.get("attachments") or []
        ],
    )


def sent_from(raw: Dict[str, Any]) -> Sent:
    return Sent(id=raw["id"], status=raw["status"])


def draft_from(raw: Dict[str, Any], confirm: Callable[[str], Sent]) -> Draft:
    preview = raw.get("preview") or {}
    return Draft(
        id=raw["id"],
        status=raw["status"],
        expires_at=raw["expires_at"],
        preview=DraftPreview(
            from_=preview.get("from", ""),
            to=list(preview.get("to") or []),
            subject=preview.get("subject", ""),
            text=preview.get("text"),
        ),
        _confirm=confirm,
    )


def webhook_from(raw: Dict[str, Any]) -> Webhook:
    return Webhook(url=raw["url"], events=list(raw.get("events") or []), secret=_text(raw.get("secret")))


def event_from(raw: Dict[str, Any]) -> Event:
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    return Event(
        id=raw["id"],
        type=raw["type"],
        created_at=raw["created_at"],
        data=EventData(
            message_id=_text(data.get("message_id")),
            address_id=_text(data.get("address_id")),
            send_id=_text(data.get("send_id")),
        ),
    )
