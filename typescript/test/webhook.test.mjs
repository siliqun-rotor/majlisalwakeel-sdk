import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { test } from "node:test";
import { WebhookVerificationError, verifyWebhook } from "../dist/esm/index.js";

const SECRET = "whsec_test";
const NOW = 1_800_000_000;
const BODY = JSON.stringify({
  id: "evt_1",
  type: "message.received",
  created_at: "2026-01-02T00:00:00Z",
  data: { message_id: "msg_1", address_id: "adr_1" },
});
const sign = (body, t = NOW, secret = SECRET) =>
  `t=${t},v1=${createHmac("sha256", secret).update(`${t}.${body}`).digest("hex")}`;
const refused = (fn, pattern) =>
  assert.throws(fn, (error) => {
    assert.ok(error instanceof WebhookVerificationError);
    assert.match(error.message, pattern);
    return true;
  });

test("a good signature returns the parsed event", () => {
  const event = verifyWebhook(BODY, sign(BODY), SECRET, { now: NOW });
  assert.deepEqual(event, {
    id: "evt_1",
    type: "message.received",
    createdAt: "2026-01-02T00:00:00Z",
    data: { messageId: "msg_1", addressId: "adr_1" },
  });
});

test("the body may be bytes and now may be a Date", () => {
  const event = verifyWebhook(Buffer.from(BODY), sign(BODY), SECRET, { now: new Date(NOW * 1000) });
  assert.equal(event.id, "evt_1");
});

test("the system clock is used when now is not given", () => {
  const t = Math.floor(Date.now() / 1000);
  assert.equal(verifyWebhook(BODY, sign(BODY, t), SECRET).id, "evt_1");
});

test("spaces around the header parts are accepted", () => {
  const [t, v1] = sign(BODY).split(",");
  assert.equal(verifyWebhook(BODY, ` ${t} , ${v1} `, SECRET, { now: NOW }).id, "evt_1");
});

test("a wrong signature is refused", () => {
  refused(() => verifyWebhook(BODY, sign(BODY, NOW, "another_secret"), SECRET, { now: NOW }), /does not match/);
});

test("a changed body is refused", () => {
  refused(() => verifyWebhook(BODY.replace("msg_1", "msg_2"), sign(BODY), SECRET, { now: NOW }), /does not match/);
});

test("a changed timestamp is refused", () => {
  const header = sign(BODY).replace(`t=${NOW}`, `t=${NOW + 1}`);
  refused(() => verifyWebhook(BODY, header, SECRET, { now: NOW }), /does not match/);
});

test("a stale request is refused", () => {
  refused(() => verifyWebhook(BODY, sign(BODY, NOW - 301), SECRET, { now: NOW }), /older than/);
});

test("a request at the edge of the tolerance is accepted, and the tolerance can be changed", () => {
  assert.equal(verifyWebhook(BODY, sign(BODY, NOW - 300), SECRET, { now: NOW }).id, "evt_1");
  refused(() => verifyWebhook(BODY, sign(BODY, NOW - 61), SECRET, { now: NOW, toleranceSeconds: 60 }), /older than/);
});

test("a malformed header is refused", () => {
  const good = sign(BODY);
  const v1 = good.split(",")[1];
  for (const header of [
    "nonsense",
    "t=abc," + v1,
    `t=${NOW}`,
    v1,
    `t=${NOW},v1=zz`,
    `t=${NOW},v1=abcd`,
    `t=${NOW},v1=`,
    good.replace("v1=", "v0="),
  ]) {
    refused(() => verifyWebhook(BODY, header, SECRET, { now: NOW }), /malformed/);
  }
});

test("a missing header or an empty secret is refused", () => {
  refused(() => verifyWebhook(BODY, undefined, SECRET, { now: NOW }), /missing/);
  refused(() => verifyWebhook(BODY, "", SECRET, { now: NOW }), /missing/);
  refused(() => verifyWebhook(BODY, sign(BODY), "", { now: NOW }), /secret/);
});

test("a signed body that is not an event is refused", () => {
  refused(() => verifyWebhook("not json", sign("not json"), SECRET, { now: NOW }), /not JSON/);
  refused(() => verifyWebhook('{"a":1}', sign('{"a":1}'), SECRET, { now: NOW }), /not an event/);
});
