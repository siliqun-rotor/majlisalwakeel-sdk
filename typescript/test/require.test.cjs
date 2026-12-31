const assert = require("node:assert/strict");
const { test } = require("node:test");

test("the CommonJS build exports the same names as the ES module build", async () => {
  const cjs = require("../dist/cjs/index.js");
  const esm = await import("../dist/esm/index.js");
  assert.deepEqual(Object.keys(cjs).sort(), Object.keys(esm).sort());
  for (const name of ["MajlisAlWakeel", "verifyWebhook", "ApiError", "AuthenticationError", "RateLimitError", "HeldForPersonError"]) {
    assert.equal(typeof cjs[name], "function", name);
  }
  assert.ok(new cjs.HeldForPersonError("held_for_person", "m", 403) instanceof cjs.ApiError);
});
