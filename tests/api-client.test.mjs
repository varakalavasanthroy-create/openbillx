import assert from "node:assert/strict";
import { test } from "node:test";
import { api, ApiError, money } from "../apps/web/app/api.ts";

test("merchant requests keep the original retry key and scope and disable caching", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ id: "sale" }),
  );
  const headers = { "Idempotency-Key": "checkout-example" };
  assert.deepEqual(
    await api("/pos/checkout", { method: "POST", headers, body: "{}" }, "shop"),
    { id: "sale" },
  );
  const [path, request] = fetch.mock.calls[0].arguments;
  assert.equal(path, "/api/v1/pos/checkout");
  assert.equal(request.headers.get("X-Tenant"), "shop");
  assert.equal(
    request.headers.get("Idempotency-Key"),
    headers["Idempotency-Key"],
  );
  assert.equal(request.headers.get("Content-Type"), "application/json");
  assert.equal(request.credentials, "same-origin");
  assert.equal(request.cache, "no-store");
  assert.deepEqual(headers, { "Idempotency-Key": "checkout-example" });
});

test("private uploads let the browser set the multipart boundary and omit merchant context", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () =>
    Response.json({}),
  );
  const body = new FormData();
  body.set("file", new Blob(["synthetic receipt"]), "sample.txt");
  await api("/documents", { method: "POST", body });
  const [, request] = fetch.mock.calls[0].arguments;
  assert.equal(request.headers.has("X-Tenant"), false);
  assert.equal(request.headers.has("Content-Type"), false);
  assert.equal(request.body, body);
});

test("validation details cannot echo private form input", async (t) => {
  t.mock.method(globalThis, "fetch", async () =>
    Response.json(
      { detail: [{ input: "synthetic personal data" }] },
      { status: 422 },
    ),
  );
  await assert.rejects(
    api("/auth/register"),
    (error) =>
      error instanceof ApiError &&
      error.status === 422 &&
      error.message === "Please check the form fields.",
  );
});

test("money preserves paise, signs and Indian grouping", () => {
  assert.equal(money(1), "₹0.01");
  assert.equal(money(-125), "-₹1.25");
  assert.equal(money(123456789), "₹12,34,567.89");
});

import { readFileSync } from "node:fs";
import { lineEstimate } from "../apps/web/app/api.ts";

test("whole-unit estimates match shared checkout vectors", () => {
  for (const row of JSON.parse(
    readFileSync(new URL("./fixtures/tender-vectors.json", import.meta.url)),
  )) {
    assert.equal(
      lineEstimate(
        row.price_minor,
        row.quantity,
        row.tax_bps,
        row.tax_inclusive,
        row.discount_minor,
      ),
      row.total_minor,
    );
  }
});
