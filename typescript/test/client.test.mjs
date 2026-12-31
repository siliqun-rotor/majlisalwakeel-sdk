import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import {
  ApiError,
  AuthenticationError,
  HeldForPersonError,
  MajlisAlWakeel,
  RateLimitError,
} from "../dist/esm/index.js";
import { API_KEY, startFakeServer } from "./fake-server.mjs";

let server;
let client;

before(async () => {
  server = await startFakeServer();
  client = new MajlisAlWakeel(API_KEY, { baseUrl: server.baseUrl });
});
after(() => server.close());

test("the constructor refuses an empty API key", () => {
  assert.throws(() => new MajlisAlWakeel(""), TypeError);
});

test("the default base URL is the public one and a trailing slash is dropped", async () => {
  const seen = [];
  const fetch = async (url) => {
    seen.push(url);
    return { status: 200, headers: { get: () => null }, text: async () => '{"addresses":[]}' };
  };
  await new MajlisAlWakeel(API_KEY, { fetch }).addresses.list();
  await new MajlisAlWakeel(API_KEY, { fetch, baseUrl: "https://example.test/" }).addresses.list();
  assert.deepEqual(seen, ["https://app.majlisalwakeel.com/v1/addresses", "https://example.test/v1/addresses"]);
});

test("every request carries the Authorization header", async () => {
  await client.addresses.list();
  assert.equal(server.last().headers.authorization, `Bearer ${API_KEY}`);
  assert.match(server.last().headers["user-agent"], /^majlisalwakeel-typescript\//);
});

test("addresses.list returns addresses with camelCase fields", async () => {
  const addresses = await client.addresses.list();
  assert.deepEqual(addresses, [
    { id: "adr_1", email: "agent@example.test", label: "support", createdAt: "2026-01-01T00:00:00Z" },
  ]);
  assert.equal(server.last().method, "GET");
  assert.equal(server.last().path, "/v1/addresses");
});

test("addresses.create sends the label", async () => {
  const address = await client.addresses.create({ label: "billing" });
  assert.equal(address.id, "adr_2");
  assert.equal(address.label, "billing");
  assert.equal(server.last().method, "POST");
  assert.deepEqual(server.last().body, { label: "billing" });
  assert.equal(server.last().headers["content-type"], "application/json");
});

test("addresses.create works with no label", async () => {
  const address = await client.addresses.create();
  assert.equal(address.label, null);
  assert.deepEqual(server.last().body, {});
});

test("addresses.delete calls DELETE and resolves to nothing", async () => {
  assert.equal(await client.addresses.delete("adr_1"), undefined);
  assert.equal(server.last().method, "DELETE");
  assert.equal(server.last().path, "/v1/addresses/adr_1");
});

test("ids are escaped in the path", async () => {
  await assert.rejects(client.addresses.delete("a/b c"), ApiError);
  assert.equal(server.last().path, "/v1/addresses/a%2Fb%20c");
});

test("messages.list returns a page with nextCursor", async () => {
  const page = await client.messages.list();
  assert.equal(page.messages.length, 2);
  assert.deepEqual(page.messages[0], {
    id: "msg_1",
    addressId: "adr_1",
    fromDomain: "example.org",
    status: "delivered",
    receivedAt: "2026-01-02T00:00:00Z",
  });
  assert.equal(page.nextCursor, "cur_1");
  assert.equal([...server.last().query.keys()].length, 0);
});

test("messages.list passes after and limit", async () => {
  const page = await client.messages.list({ after: "cur_1", limit: 10 });
  assert.deepEqual(page, { messages: [], nextCursor: null });
  assert.equal(server.last().query.get("after"), "cur_1");
  assert.equal(server.last().query.get("limit"), "10");
});

test("messages.read returns the message", async () => {
  const message = await client.messages.read("msg_1");
  assert.equal(message.addressId, "adr_1");
  assert.equal(message.from, "someone@example.org");
  assert.deepEqual(message.to, ["agent@example.test"]);
  assert.equal(message.text, "Hi there");
  assert.equal(message.html, null);
  assert.equal(message.receivedAt, "2026-01-02T00:00:00Z");
  assert.deepEqual(message.attachments, [{ filename: "a.pdf", contentType: "application/pdf", size: 1200 }]);
});

test("messages.read throws HeldForPersonError on 403 held_for_person", async () => {
  await assert.rejects(client.messages.read("msg_kept"), (error) => {
    assert.ok(error instanceof HeldForPersonError);
    assert.ok(error instanceof ApiError);
    assert.equal(error.code, "held_for_person");
    assert.equal(error.status, 403);
    assert.equal(error.name, "HeldForPersonError");
    return true;
  });
});

test("another 403 is a plain ApiError", async () => {
  await assert.rejects(client.messages.read("msg_forbidden"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.ok(!(error instanceof HeldForPersonError));
    assert.equal(error.code, "forbidden");
    return true;
  });
});

test("401 is an AuthenticationError", async () => {
  const wrong = new MajlisAlWakeel("wrong_key", { baseUrl: server.baseUrl });
  await assert.rejects(wrong.addresses.list(), (error) => {
    assert.ok(error instanceof AuthenticationError);
    assert.equal(error.code, "unauthorized");
    assert.equal(error.status, 401);
    assert.equal(error.message, "Bad API key.");
    return true;
  });
});

test("429 is a RateLimitError with the wait", async () => {
  await assert.rejects(client.messages.read("msg_limit"), (error) => {
    assert.ok(error instanceof RateLimitError);
    assert.equal(error.code, "rate_limited");
    assert.equal(error.status, 429);
    assert.equal(error.retryAfterSeconds, 7);
    return true;
  });
});

test("an error answer that is not JSON is still an ApiError", async () => {
  await assert.rejects(client.messages.read("msg_broken"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 500);
    assert.equal(error.code, "unknown_error");
    return true;
  });
});

test("a request that cannot connect is an ApiError with status 0", async () => {
  const fetch = async () => {
    throw new Error("connect refused");
  };
  await assert.rejects(new MajlisAlWakeel(API_KEY, { fetch }).addresses.list(), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.code, "connection_error");
    assert.equal(error.status, 0);
    return true;
  });
});

test("send.draft posts the draft and returns a preview; nothing is confirmed", async () => {
  const count = server.requests.length;
  const draft = await client.send.draft({
    fromAddressId: "adr_1",
    to: "someone@example.org",
    subject: "Re: Hello",
    text: "Thanks",
    html: "<p>Thanks</p>",
    inReplyTo: "msg_1",
  });
  assert.equal(server.requests.length, count + 1);
  assert.equal(server.last().path, "/v1/send");
  assert.deepEqual(server.last().body, {
    from_address_id: "adr_1",
    to: ["someone@example.org"],
    subject: "Re: Hello",
    text: "Thanks",
    html: "<p>Thanks</p>",
    in_reply_to: "msg_1",
  });
  assert.equal(server.last().headers["idempotency-key"], undefined);
  assert.equal(draft.id, "drf_1");
  assert.equal(draft.status, "needs_confirmation");
  assert.equal(draft.expiresAt, "2026-01-02T00:15:00Z");
  assert.deepEqual(draft.preview, {
    from: "agent@example.test",
    to: ["someone@example.org"],
    subject: "Re: Hello",
    text: "Thanks",
  });
});

test("send.draft sends the Idempotency-Key header", async () => {
  await client.send.draft(
    { fromAddressId: "adr_1", to: ["a@example.org", "b@example.org"], subject: "Hi" },
    { idempotencyKey: "key-42" },
  );
  assert.equal(server.last().headers["idempotency-key"], "key-42");
  assert.deepEqual(server.last().body.to, ["a@example.org", "b@example.org"]);
});

test("draft.confirm() sends the draft", async () => {
  const draft = await client.send.draft({ fromAddressId: "adr_1", to: "a@example.org", subject: "Hi" });
  const sent = await draft.confirm();
  assert.deepEqual(sent, { id: "snd_1", status: "queued" });
  assert.equal(server.last().method, "POST");
  assert.equal(server.last().path, "/v1/send/drf_1/confirm");
  assert.equal(server.last().body, undefined);
});

test("send.confirm(draftId) sends a draft by id", async () => {
  assert.deepEqual(await client.send.confirm("drf_1"), { id: "snd_1", status: "queued" });
});

test("send.confirm on an expired draft is an ApiError with the API code", async () => {
  await assert.rejects(client.send.confirm("drf_old"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.code, "draft_expired");
    assert.equal(error.status, 410);
    return true;
  });
});

test("webhook.set returns url, secret and events", async () => {
  const webhook = await client.webhook.set("https://example.org/hook");
  assert.deepEqual(webhook, {
    url: "https://example.org/hook",
    secret: "whsec_test",
    events: ["message.received", "send.delivered"],
  });
  assert.equal(server.last().method, "PUT");
  assert.deepEqual(server.last().body, { url: "https://example.org/hook" });
});

test("webhook.remove calls DELETE", async () => {
  assert.equal(await client.webhook.remove(), undefined);
  assert.equal(server.last().method, "DELETE");
  assert.equal(server.last().path, "/v1/webhook");
});

test("there is no polling helper", () => {
  for (const name of ["listen", "watch", "poll", "stream", "subscribe"]) {
    assert.equal(client[name], undefined);
    assert.equal(client.messages[name], undefined);
  }
});
