import { test, expect, type Page } from "@playwright/test";

async function shop(page: Page) {
  const origin = "http://localhost:3000";
  async function post(path: string, data: unknown) {
    const response = await page.request.post("/api/v1" + path, {
      headers: { Origin: origin },
      data,
    });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  }
  await post("/auth/register", {
    name: "Operator",
    business: "Two register test",
    email: "tills-" + crypto.randomUUID() + "@example.test",
    password: "Synthetic-browser-workflow-42",
  });
  const [store] = await (await page.request.get("/api/v1/stores")).json();
  const product = await post("/products", {
    name: "Cardamom",
    sku: "CARD",
    price_minor: 10001,
    tax_bps: 1800,
  });
  await post("/inventory/adjust", {
    store_id: store.id,
    product_id: product.id,
    reason: "Opening stock",
    quantity: "2",
  });
  return store.id;
}
async function openCheckout(page: Page) {
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Checkout", exact: true })
    .click();
  await expect(page.getByRole("button", { name: /Cardamom/ })).toBeVisible();
}

test("two isolated tills reconnect in reverse order after a lost acknowledgement", async ({
  browser,
  page,
  context,
}) => {
  test.setTimeout(120000);
  const store = await shop(page);
  const second = await browser.newContext({
    storageState: await context.storageState(),
  });
  const other = await second.newPage();
  for (const till of [page, other]) {
    await openCheckout(till);
    await till.context().setOffline(true);
    await till.getByRole("button", { name: /Cardamom/ }).click();
    await till.getByRole("button", { name: /Save provisional sale/ }).click();
    await expect(
      till.getByText("1 provisional sale on this device"),
    ).toBeVisible();
  }
  await second.setOffline(false);
  const keys: string[] = [];
  await other.route("**/api/v1/pos/checkout", async (route) => {
    keys.push(route.request().headers()["idempotency-key"]);
    expect(route.request().postDataJSON().lines[0].quote.price_minor).toBe(
      10001,
    );
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    if (keys.length === 1) await route.abort("failed");
    else await route.fulfill({ response });
  });
  const sync = other.getByRole("button", { name: "Sync now" });
  await sync.click();
  await expect.poll(() => keys.length).toEqual(1);
  await expect(sync).toBeEnabled();
  await expect(
    other.getByText("1 provisional sale on this device"),
  ).toBeVisible();
  await sync.click();
  await expect(
    other.getByText("1 provisional sale on this device"),
  ).toHaveCount(0);
  expect(keys).toEqual([keys[0], keys[0]]);
  await context.setOffline(false);
  await page.getByRole("button", { name: "Sync now" }).click();
  await expect(page.getByText("1 provisional sale on this device")).toHaveCount(
    0,
  );
  const invoices = await (await page.request.get("/api/v1/invoices")).json();
  expect(invoices).toHaveLength(2);
  expect(invoices[0].number).not.toBe(invoices[1].number);
  const [product] = await (
    await page.request.get("/api/v1/products?store_id=" + store)
  ).json();
  expect(Number(product.stock)).toBe(0);
  const movements = await (
    await page.request.get("/api/v1/inventory/history")
  ).json();
  expect(
    movements.filter((r: { reason: string }) => r.reason === "sale"),
  ).toHaveLength(2);
  // A replay intentionally returns no private token. Rotate the lost link and
  // open it without merchant cookies, just as a buyer would on another phone.
  const guest = await browser.newPage({
    viewport: { width: 390, height: 844 },
  });
  for (const invoice of invoices) {
    const rotated = await page.request.post(
      "/api/v1/invoices/" + invoice.id + "/receipt-link",
      { headers: { Origin: "http://localhost:3000" } },
    );
    expect(rotated.ok()).toBe(true);
    await guest.goto(
      "http://localhost:3000/r/" + (await rotated.json()).receipt_token,
    );
    await expect(guest.locator(".receipt-paper")).toContainText(invoice.number);
    await expect(guest.locator(".receipt-lines")).toContainText("Cardamom");
  }
  await guest.close();
  await second.close();
});

test("unpaid checkout, buyer review request and a manually verified bank transfer", async ({
  page,
  browser,
}) => {
  test.setTimeout(120000);
  await shop(page);
  await openCheckout(page);
  await page.getByRole("button", { name: /Cardamom/ }).click();
  await page
    .getByRole("combobox", { name: "Payment" })
    .selectOption("external_pending");
  await page.getByRole("button", { name: /Issue unpaid invoice/ }).click();
  const link = await page
    .getByRole("link", { name: /Open customer receipt/ })
    .getAttribute("href");
  const guest = await browser.newPage();
  await guest.goto("http://localhost:3000" + link);
  await guest.getByLabel("Receipt language").selectOption("te");
  await expect(guest.getByText("మొత్తం", { exact: true })).toBeVisible();
  await guest.getByLabel("Print width").selectOption("58");
  await guest.emulateMedia({ media: "print" });
  await expect(guest.getByText("Request a GSTIN correction")).toBeHidden();
  await expect(guest.locator(".receipt-paper")).toHaveAttribute(
    "data-width",
    "58",
  );
  await guest.emulateMedia({ media: "screen" });
  await guest.getByText("Request a GSTIN correction").click();
  await guest.getByLabel("Buyer GSTIN").fill("36ABCDE1234F1Z1");
  await guest.getByRole("button", { name: "Submit for review" }).click();
  await expect(guest.getByText(/Submitted for merchant review/)).toBeVisible();
  await guest.close();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Accounting" })
    .click();
  await page.getByLabel("Bank reference").fill("TEST-001");
  await page.getByLabel("Gross amount").fill("118.01");
  await page.getByLabel("Processing fee").fill("1.00");
  await page.getByLabel("I verified the transfer").check();
  await page.getByRole("button", { name: "Record transfer" }).click();
  await expect(page.getByText("Recorded · ₹117.01")).toBeVisible();
  await page.getByLabel("Statement reference").fill("TEST-001");
  await page.getByLabel("Net amount").fill("117.01");
  await page.getByRole("button", { name: "Compare without posting" }).click();
  await expect(page.getByText(/TEST-001 · matched/)).toBeVisible();
  await page.getByRole("button", { name: "Load review queue" }).click();
  await page.getByRole("button", { name: "Record decision" }).click();
  await expect(
    page.getByText("pending tax review", { exact: true }),
  ).toBeVisible();
});
