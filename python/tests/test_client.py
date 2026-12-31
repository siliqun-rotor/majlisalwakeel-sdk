from __future__ import annotations

import socket
import unittest

from majlisalwakeel import (
    Address,
    ApiError,
    Attachment,
    AuthenticationError,
    DraftPreview,
    HeldForPersonError,
    MajlisAlWakeel,
    MessagePage,
    MessageSummary,
    RateLimitError,
    Sent,
    Webhook,
)
from majlisalwakeel.client import DEFAULT_BASE_URL

from .fake_server import API_KEY, FakeServer


class ClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = FakeServer()
        cls.server.__enter__()
        cls.client = MajlisAlWakeel(API_KEY, base_url=cls.server.base_url + "/")

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None, None, None)

    @property
    def last(self):
        return self.server.last

    def test_the_constructor_refuses_an_empty_api_key(self):
        with self.assertRaises(ValueError):
            MajlisAlWakeel("")
        with self.assertRaises(ValueError):
            MajlisAlWakeel("  ")

    def test_the_default_base_url_is_the_public_one(self):
        self.assertEqual(DEFAULT_BASE_URL, "https://app.majlisalwakeel.com")
        self.assertEqual(MajlisAlWakeel(API_KEY).addresses._transport._base_url, DEFAULT_BASE_URL)

    def test_every_request_carries_the_authorization_header(self):
        self.client.addresses.list()
        self.assertEqual(self.last.headers["Authorization"], f"Bearer {API_KEY}")
        self.assertTrue(self.last.headers["User-Agent"].startswith("majlisalwakeel-python/"))

    def test_addresses_list(self):
        addresses = self.client.addresses.list()
        self.assertEqual(
            addresses,
            [Address(id="adr_1", email="agent@example.test", label="support", created_at="2026-01-01T00:00:00Z")],
        )
        self.assertEqual((self.last.method, self.last.path), ("GET", "/v1/addresses"))

    def test_addresses_create_sends_the_label(self):
        address = self.client.addresses.create(label="billing")
        self.assertEqual((address.id, address.label), ("adr_2", "billing"))
        self.assertEqual(self.last.method, "POST")
        self.assertEqual(self.last.body, {"label": "billing"})
        self.assertEqual(self.last.headers["Content-Type"], "application/json")

    def test_addresses_create_works_with_no_label(self):
        address = self.client.addresses.create()
        self.assertIsNone(address.label)
        self.assertEqual(self.last.body, {})

    def test_addresses_delete(self):
        self.assertIsNone(self.client.addresses.delete("adr_1"))
        self.assertEqual((self.last.method, self.last.path), ("DELETE", "/v1/addresses/adr_1"))

    def test_ids_are_escaped_in_the_path(self):
        with self.assertRaises(ApiError):
            self.client.addresses.delete("a/b c")
        self.assertEqual(self.last.path, "/v1/addresses/a%2Fb%20c")

    def test_messages_list_returns_a_page_with_next_cursor(self):
        page = self.client.messages.list()
        self.assertIsInstance(page, MessagePage)
        self.assertEqual(len(page.messages), 2)
        self.assertEqual(
            page.messages[0],
            MessageSummary(id="msg_1", address_id="adr_1", from_domain="example.org", status="delivered",
                           received_at="2026-01-02T00:00:00Z"),
        )
        self.assertEqual(page.next_cursor, "cur_1")
        self.assertEqual(self.last.query, {})

    def test_messages_list_passes_after_and_limit(self):
        page = self.client.messages.list(after="cur_1", limit=10)
        self.assertEqual(page, MessagePage(messages=[], next_cursor=None))
        self.assertEqual(self.last.query, {"after": ["cur_1"], "limit": ["10"]})

    def test_messages_read(self):
        message = self.client.messages.read("msg_1")
        self.assertEqual(message.address_id, "adr_1")
        self.assertEqual(message.from_, "someone@example.org")
        self.assertEqual(message.to, ["agent@example.test"])
        self.assertEqual(message.subject, "Hello")
        self.assertEqual(message.text, "Hi there")
        self.assertIsNone(message.html)
        self.assertEqual(message.received_at, "2026-01-02T00:00:00Z")
        self.assertEqual(message.attachments, [Attachment(filename="a.pdf", content_type="application/pdf", size=1200)])

    def test_messages_read_raises_held_for_person_error(self):
        with self.assertRaises(HeldForPersonError) as caught:
            self.client.messages.read("msg_kept")
        error = caught.exception
        self.assertIsInstance(error, ApiError)
        self.assertEqual((error.code, error.status), ("held_for_person", 403))
        self.assertEqual(str(error), "This message is for a person.")

    def test_another_403_is_a_plain_api_error(self):
        with self.assertRaises(ApiError) as caught:
            self.client.messages.read("msg_forbidden")
        self.assertNotIsInstance(caught.exception, HeldForPersonError)
        self.assertEqual(caught.exception.code, "forbidden")

    def test_401_is_an_authentication_error(self):
        wrong = MajlisAlWakeel("wrong_key", base_url=self.server.base_url)
        with self.assertRaises(AuthenticationError) as caught:
            wrong.addresses.list()
        error = caught.exception
        self.assertEqual((error.code, error.status, error.message), ("unauthorized", 401, "Bad API key."))

    def test_429_is_a_rate_limit_error_with_the_wait(self):
        with self.assertRaises(RateLimitError) as caught:
            self.client.messages.read("msg_limit")
        error = caught.exception
        self.assertEqual((error.code, error.status, error.retry_after_seconds), ("rate_limited", 429, 7))

    def test_an_error_answer_that_is_not_json_is_still_an_api_error(self):
        with self.assertRaises(ApiError) as caught:
            self.client.messages.read("msg_broken")
        self.assertEqual((caught.exception.code, caught.exception.status), ("unknown_error", 500))

    def test_a_request_that_cannot_connect_is_an_api_error_with_status_0(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        client = MajlisAlWakeel(API_KEY, base_url=f"http://127.0.0.1:{port}", timeout=2)
        with self.assertRaises(ApiError) as caught:
            client.addresses.list()
        self.assertEqual((caught.exception.code, caught.exception.status), ("connection_error", 0))

    def test_send_draft_returns_a_preview_and_confirms_nothing(self):
        count = len(self.server.requests)
        draft = self.client.send.draft(
            from_address_id="adr_1",
            to="someone@example.org",
            subject="Re: Hello",
            text="Thanks",
            html="<p>Thanks</p>",
            in_reply_to="msg_1",
        )
        self.assertEqual(len(self.server.requests), count + 1)
        self.assertEqual((self.last.method, self.last.path), ("POST", "/v1/send"))
        self.assertEqual(
            self.last.body,
            {
                "from_address_id": "adr_1",
                "to": ["someone@example.org"],
                "subject": "Re: Hello",
                "text": "Thanks",
                "html": "<p>Thanks</p>",
                "in_reply_to": "msg_1",
            },
        )
        self.assertIsNone(self.last.headers.get("Idempotency-Key"))
        self.assertEqual((draft.id, draft.status, draft.expires_at), ("drf_1", "needs_confirmation", "2026-01-02T00:15:00Z"))
        self.assertEqual(
            draft.preview,
            DraftPreview(from_="agent@example.test", to=["someone@example.org"], subject="Re: Hello", text="Thanks"),
        )

    def test_send_draft_sends_the_idempotency_key_header(self):
        self.client.send.draft(
            from_address_id="adr_1", to=["a@example.org", "b@example.org"], subject="Hi", idempotency_key="key-42"
        )
        self.assertEqual(self.last.headers["Idempotency-Key"], "key-42")
        self.assertEqual(self.last.body["to"], ["a@example.org", "b@example.org"])

    def test_draft_confirm_sends_the_draft(self):
        draft = self.client.send.draft(from_address_id="adr_1", to="a@example.org", subject="Hi")
        sent = draft.confirm()
        self.assertEqual(sent, Sent(id="snd_1", status="queued"))
        self.assertEqual((self.last.method, self.last.path), ("POST", "/v1/send/drf_1/confirm"))
        self.assertIsNone(self.last.body)

    def test_send_confirm_by_id(self):
        self.assertEqual(self.client.send.confirm("drf_1"), Sent(id="snd_1", status="queued"))

    def test_send_confirm_on_an_expired_draft(self):
        with self.assertRaises(ApiError) as caught:
            self.client.send.confirm("drf_old")
        self.assertEqual((caught.exception.code, caught.exception.status), ("draft_expired", 410))

    def test_webhook_set(self):
        webhook = self.client.webhook.set("https://example.org/hook")
        self.assertEqual(
            webhook,
            Webhook(url="https://example.org/hook", events=["message.received", "send.delivered"], secret="whsec_test"),
        )
        self.assertEqual(self.last.method, "PUT")
        self.assertEqual(self.last.body, {"url": "https://example.org/hook"})

    def test_webhook_remove(self):
        self.assertIsNone(self.client.webhook.remove())
        self.assertEqual((self.last.method, self.last.path), ("DELETE", "/v1/webhook"))

    def test_there_is_no_polling_helper(self):
        for name in ("listen", "watch", "poll", "stream", "subscribe"):
            self.assertFalse(hasattr(self.client, name))
            self.assertFalse(hasattr(self.client.messages, name))


if __name__ == "__main__":
    unittest.main()
