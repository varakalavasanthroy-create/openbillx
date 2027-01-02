import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { api, ApiError } from "../../apps/web/app/api.ts";

// Supply the origin normally provided by the browser. Retain real HTTP and
// status processing, with automatic redirects and remote origins disabled.
const { LOCAL_API, FIXTURE } = process.env;
assert.match(LOCAL_API, /^http:\/\/127\.0\.0\.1:\d+$/);
const send = globalThis.fetch;
globalThis.fetch = (path, init) => {
  const url = new URL(path, LOCAL_API);
  assert.equal(url.origin, LOCAL_API);
  return send(url, { ...init, redirect: "error" });
};
const write = (path, body, token) =>
  api(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: token ? { Authorization: "Bearer " + token } : {},
  });

if (process.argv[2] === "seed") {
  await assert.rejects(
    api("/me"),
    (err) => err instanceof ApiError && err.status === 401,
  );
  const password = randomBytes(24).toString("hex");
  writeFileSync(FIXTURE, password, { mode: 0o600, flag: "wx" });
  const create = async (role, business) =>
    (
      await write("/auth/register", {
        name: "Local test",
        email: role + "@example.test",
        password,
        business,
      })
    ).access_token;
  const owner = await create("merchant", "Local register");
  const buyer = await create("consumer", null);
  const [store] = await api("/stores", {
    headers: { Authorization: "Bearer " + owner },
  });
  const item = await write(
    "/products",
    {
      name: "Local notebook",
      sku: "BOOK",
      price_minor: 1250,
      tax_bps: 0,
    },
    owner,
  );
  await write(
    "/inventory/adjust",
    {
      store_id: store.id,
      product_id: item.id,
      quantity: "2",
      reason: "Test opening",
    },
    owner,
  );
  await write(
    "/wallet",
    {
      merchant: "Local bookseller",
      purchased_on: "2026-01-02",
      amount_minor: 925,
    },
    buyer,
  );
  console.log(
    "Web client rejected anonymous access and created synthetic purchase and stock.",
  );
} else {
  const { access_token } = await write("/auth/login", {
    email: "merchant@example.test",
    password: readFileSync(FIXTURE, "utf8"),
  });
  const headers = { Authorization: "Bearer " + access_token };
  const invoices = await api("/invoices", { headers });
  assert.equal(invoices.length, 1);
  assert.equal(invoices[0].total_minor, 1250);
  assert.equal(
    (await api("/accounting/trial-balance", { headers })).balanced,
    true,
  );
  assert.equal((await api("/wallet", { headers })).length, 0);
  console.log(
    "Web client confirmed one mobile invoice, balanced journals and wallet isolation.",
  );
}
