"""Majlis al-Wakeel SDK for Python: email addresses for AI agents."""
from .client import DEFAULT_BASE_URL, VERSION, MajlisAlWakeel
from .errors import (
    ApiError,
    AuthenticationError,
    HeldForPersonError,
    RateLimitError,
    WebhookVerificationError,
)
from .models import (
    Address,
    Attachment,
    Draft,
    DraftPreview,
    Event,
    EventData,
    Message,
    MessagePage,
    MessageSummary,
    Sent,
    Webhook,
)
from .webhook import verify_webhook

__version__ = VERSION

__all__ = [
    "MajlisAlWakeel",
    "verify_webhook",
    "ApiError",
    "AuthenticationError",
    "RateLimitError",
    "HeldForPersonError",
    "WebhookVerificationError",
    "Address",
    "Attachment",
    "Draft",
    "DraftPreview",
    "Event",
    "EventData",
    "Message",
    "MessagePage",
    "MessageSummary",
    "Sent",
    "Webhook",
    "DEFAULT_BASE_URL",
    "VERSION",
    "__version__",
]
