from __future__ import annotations

import hashlib
import hmac
import json
import time
import unittest

from majlisalwakeel import Event, EventData, WebhookVerificationError, verify_webhook

SECRET = "whsec_test"
NOW = 1_800_000_000
BODY = json.dumps(
    {
        "id": "evt_1",
        "type": "message.received",
        "created_at": "2026-01-02T00:00:00Z",
        "data": {"message_id": "msg_1", "address_id": "adr_1"},
    }
)


def sign(body, t=NOW, secret=SECRET):
    digest = hmac.new(secret.encode(), f"{t}.{body}".encode(), hashlib.sha256).hexdigest()
    return f"t={t},v1={digest}"


class VerifyWebhookTest(unittest.TestCase):
    def refused(self, pattern, *args, **kwargs):
        with self.assertRaisesRegex(WebhookVerificationError, pattern):
            verify_webhook(*args, **kwargs)

    def test_a_good_signature_returns_the_parsed_event(self):
        event = verify_webhook(BODY, sign(BODY), SECRET, now=NOW)
        self.assertEqual(
            event,
            Event(
                id="evt_1",
                type="message.received",
                created_at="2026-01-02T00:00:00Z",
                data=EventData(message_id="msg_1", address_id="adr_1", send_id=None),
            ),
        )

    def test_the_body_may_be_bytes(self):
        self.assertEqual(verify_webhook(BODY.encode(), sign(BODY), SECRET, now=NOW).id, "evt_1")

    def test_the_system_clock_is_used_when_now_is_not_given(self):
        t = int(time.time())
        self.assertEqual(verify_webhook(BODY, sign(BODY, t), SECRET).id, "evt_1")

    def test_spaces_around_the_header_parts_are_accepted(self):
        t, v1 = sign(BODY).split(",")
        self.assertEqual(verify_webhook(BODY, f" {t} , {v1} ", SECRET, now=NOW).id, "evt_1")

    def test_a_wrong_signature_is_refused(self):
        self.refused("does not match", BODY, sign(BODY, NOW, "another_secret"), SECRET, now=NOW)

    def test_a_changed_body_is_refused(self):
        self.refused("does not match", BODY.replace("msg_1", "msg_2"), sign(BODY), SECRET, now=NOW)

    def test_a_changed_timestamp_is_refused(self):
        header = sign(BODY).replace(f"t={NOW}", f"t={NOW + 1}")
        self.refused("does not match", BODY, header, SECRET, now=NOW)

    def test_a_stale_request_is_refused(self):
        self.refused("older than", BODY, sign(BODY, NOW - 301), SECRET, now=NOW)

    def test_the_edge_of_the_tolerance_and_a_changed_tolerance(self):
        self.assertEqual(verify_webhook(BODY, sign(BODY, NOW - 300), SECRET, now=NOW).id, "evt_1")
        self.refused("older than", BODY, sign(BODY, NOW - 61), SECRET, now=NOW, tolerance_seconds=60)

    def test_a_malformed_header_is_refused(self):
        good = sign(BODY)
        v1 = good.split(",")[1]
        for header in (
            "nonsense",
            "t=abc," + v1,
            f"t={NOW}",
            v1,
            f"t={NOW},v1=zz",
            f"t={NOW},v1=abcd",
            f"t={NOW},v1=",
            good.replace("v1=", "v0="),
        ):
            with self.subTest(header=header):
                self.refused("malformed", BODY, header, SECRET, now=NOW)

    def test_a_missing_header_or_an_empty_secret_is_refused(self):
        self.refused("missing", BODY, None, SECRET, now=NOW)
        self.refused("missing", BODY, "", SECRET, now=NOW)
        self.refused("secret", BODY, sign(BODY), "", now=NOW)

    def test_a_signed_body_that_is_not_an_event_is_refused(self):
        self.refused("not JSON", "not json", sign("not json"), SECRET, now=NOW)
        self.refused("not an event", '{"a":1}', sign('{"a":1}'), SECRET, now=NOW)


if __name__ == "__main__":
    unittest.main()
