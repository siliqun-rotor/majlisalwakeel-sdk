// A local stand-in for the API, speaking the shapes of spec/openapi.yaml. It records every request.
import { createServer } from "node:http";

export const API_KEY = "test_key_123";

const ADDRESS = { id: "adr_1", email: "agent@example.test", label: "support", created_at: "2026-01-01T00:00:00Z" };
const MESSAGE = {
  id: "msg_1",
  address_id: "adr_1",
  from: "someone@example.org",
  to: ["agent@example.test"],
  subject: "Hello",
  text: "Hi there",
  html: null,
  received_at: "2026-01-02T00:00:00Z",
  attachments: [{ filename: "a.pdf", content_type: "application/pdf", size: 1200 }],
};
const fail = (status, code, message, headers = {}) => ({ status, json: { error: { code, message } }, headers });

function route(method, path, query, body) {
  if (method === "GET" && path === "/v1/addresses") return { status: 200, json: { addresses: [ADDRESS] } };
  if (method === "POST" && path === "/v1/addresses") {
    return { status: 201, json: { ...ADDRESS, id: "adr_2", label: body?.label ?? null } };
  }
  if (method === "DELETE" && path === "/v1/addresses/adr_1") return { status: 204 };
  if (method === "DELETE" && path.startsWith("/v1/addresses/")) return fail(404, "not_found", "No such address.");
  if (method === "GET" && path === "/v1/messages") {
    if (query.get("after") === "cur_1") {
      return { status: 200, json: { messages: [], next_cursor: null } };
    }
    return {
      status: 200,
      json: {
        messages: [
          { id: "msg_1", address_id: "adr_1", from_domain: "example.org", status: "delivered", received_at: MESSAGE.received_at },
          { id: "msg_kept", address_id: "adr_1", from_domain: null, status: "held", received_at: MESSAGE.received_at },
        ],
        next_cursor: "cur_1",
      },
    };
  }
  if (method === "GET" && path === "/v1/messages/msg_1") return { status: 200, json: MESSAGE };
  if (method === "GET" && path === "/v1/messages/msg_kept") return fail(403, "held_for_person", "This message is for a person.");
  if (method === "GET" && path === "/v1/messages/msg_forbidden") return fail(403, "forbidden", "Not yours.");
  if (method === "GET" && path === "/v1/messages/msg_limit") return fail(429, "rate_limited", "Slow down.", { "Retry-After": "7" });
  if (method === "GET" && path === "/v1/messages/msg_broken") return { status: 500, text: "<html>bad gateway</html>" };
  if (method === "POST" && path === "/v1/send") {
    return {
      status: 201,
      json: {
        id: "drf_1",
        status: "needs_confirmation",
        expires_at: "2026-01-02T00:15:00Z",
        preview: { from: ADDRESS.email, to: body.to, subject: body.subject, text: body.text ?? null },
      },
    };
  }
  if (method === "POST" && path === "/v1/send/drf_1/confirm") return { status: 202, json: { id: "snd_1", status: "queued" } };
  if (method === "POST" && path === "/v1/send/drf_old/confirm") return fail(410, "draft_expired", "The draft expired.");
  if (method === "PUT" && path === "/v1/webhook") {
    return { status: 200, json: { url: body.url, secret: "whsec_test", events: ["message.received", "send.delivered"] } };
  }
  if (method === "DELETE" && path === "/v1/webhook") return { status: 204 };
  return fail(404, "not_found", "No such route.");
}

/** Starts the server on a free local port. Returns { baseUrl, requests, close }. */
export async function startFakeServer() {
  const requests = [];
  const server = createServer((req, res) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      const url = new URL(req.url, "http://localhost");
      const raw = Buffer.concat(chunks).toString("utf8");
      const body = raw === "" ? undefined : JSON.parse(raw);
      requests.push({ method: req.method, path: url.pathname, query: url.searchParams, headers: req.headers, body });
      const answer =
        req.headers.authorization === `Bearer ${API_KEY}`
          ? route(req.method, url.pathname, url.searchParams, body)
          : fail(401, "unauthorized", "Bad API key.");
      const payload = answer.text ?? (answer.json === undefined ? "" : JSON.stringify(answer.json));
      res.writeHead(answer.status, {
        "Content-Type": answer.text ? "text/html" : "application/json",
        ...(answer.headers ?? {}),
      });
      res.end(payload);
    });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    baseUrl: `http://127.0.0.1:${server.address().port}`,
    requests,
    last: () => requests[requests.length - 1],
    close: () => new Promise((resolve) => server.close(resolve)),
  };
}
