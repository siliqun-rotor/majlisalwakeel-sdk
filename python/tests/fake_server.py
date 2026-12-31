"""A local stand-in for the API, speaking the shapes of spec/openapi.yaml. It records every request."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

API_KEY = "test_key_123"

ADDRESS = {"id": "adr_1", "email": "agent@example.test", "label": "support", "created_at": "2026-01-01T00:00:00Z"}
MESSAGE = {
    "id": "msg_1",
    "address_id": "adr_1",
    "from": "someone@example.org",
    "to": ["agent@example.test"],
    "subject": "Hello",
    "text": "Hi there",
    "html": None,
    "received_at": "2026-01-02T00:00:00Z",
    "attachments": [{"filename": "a.pdf", "content_type": "application/pdf", "size": 1200}],
}


def fail(status, code, message, headers=None):
    return status, {"error": {"code": code, "message": message}}, headers or {}


def route(method, path, query, body):
    if method == "GET" and path == "/v1/addresses":
        return 200, {"addresses": [ADDRESS]}, {}
    if method == "POST" and path == "/v1/addresses":
        return 201, dict(ADDRESS, id="adr_2", label=(body or {}).get("label")), {}
    if method == "DELETE" and path == "/v1/addresses/adr_1":
        return 204, None, {}
    if method == "DELETE" and path.startswith("/v1/addresses/"):
        return fail(404, "not_found", "No such address.")
    if method == "GET" and path == "/v1/messages":
        if query.get("after") == ["cur_1"]:
            return 200, {"messages": [], "next_cursor": None}, {}
        return 200, {
            "messages": [
                {"id": "msg_1", "address_id": "adr_1", "from_domain": "example.org", "status": "delivered",
                 "received_at": MESSAGE["received_at"]},
                {"id": "msg_kept", "address_id": "adr_1", "from_domain": None, "status": "held",
                 "received_at": MESSAGE["received_at"]},
            ],
            "next_cursor": "cur_1",
        }, {}
    if method == "GET" and path == "/v1/messages/msg_1":
        return 200, MESSAGE, {}
    if method == "GET" and path == "/v1/messages/msg_kept":
        return fail(403, "held_for_person", "This message is for a person.")
    if method == "GET" and path == "/v1/messages/msg_forbidden":
        return fail(403, "forbidden", "Not yours.")
    if method == "GET" and path == "/v1/messages/msg_limit":
        return fail(429, "rate_limited", "Slow down.", {"Retry-After": "7"})
    if method == "GET" and path == "/v1/messages/msg_broken":
        return 500, "<html>bad gateway</html>", {}
    if method == "POST" and path == "/v1/send":
        return 201, {
            "id": "drf_1",
            "status": "needs_confirmation",
            "expires_at": "2026-01-02T00:15:00Z",
            "preview": {"from": ADDRESS["email"], "to": body["to"], "subject": body["subject"], "text": body.get("text")},
        }, {}
    if method == "POST" and path == "/v1/send/drf_1/confirm":
        return 202, {"id": "snd_1", "status": "queued"}, {}
    if method == "POST" and path == "/v1/send/drf_old/confirm":
        return fail(410, "draft_expired", "The draft expired.")
    if method == "PUT" and path == "/v1/webhook":
        return 200, {"url": body["url"], "secret": "whsec_test", "events": ["message.received", "send.delivered"]}, {}
    if method == "DELETE" and path == "/v1/webhook":
        return 204, None, {}
    return fail(404, "not_found", "No such route.")


class Recorded:
    def __init__(self, method, path, query, headers, body):
        self.method, self.path, self.query, self.headers, self.body = method, path, query, headers, body


class FakeServer:
    """``with FakeServer() as server:`` gives ``server.base_url`` and ``server.requests``."""

    def __init__(self):
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _handle(self):
                url = urlsplit(self.path)
                query = parse_qs(url.query)
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8") if length else ""
                body = json.loads(raw) if raw else None
                # url.path stays escaped, as it was sent.
                outer.requests.append(Recorded(self.command, url.path, query, self.headers, body))
                if self.headers.get("Authorization") == f"Bearer {API_KEY}":
                    status, payload, headers = route(self.command, url.path, query, body)
                else:
                    status, payload, headers = fail(401, "unauthorized", "Bad API key.")
                if payload is None:
                    data, kind = b"", "application/json"
                elif isinstance(payload, str):
                    data, kind = payload.encode("utf-8"), "text/html"
                else:
                    data, kind = json.dumps(payload).encode("utf-8"), "application/json"
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = _handle

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def last(self):
        return self.requests[-1]

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
