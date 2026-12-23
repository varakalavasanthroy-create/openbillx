import { expect, test } from "@playwright/test";

test("enabled store catalog survives an offline reload and syncs one provisional sale", async ({
  page,
  context,
}) => {
  async function post(path: string, data: unknown) {
    const response = await page.request.post("/api/v1" + path, {
      data,
      headers: { Origin: "http://localhost:3000" },
    });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  }
  await post("/auth/register", {
    email: `offline-reload-${Date.now()}@example.test`,
    password: "Synthetic-offline-test-password",
    name: "Offline test operator",
    business: "Offline test shop",
  });
  const [store] = await (await page.request.get("/api/v1/stores")).json();
  const product = await post("/products", {
    sku: "OFFLINE-TEA",
    name: "Reload Test Tea",
    price_minor: 10000,
    tax_bps: 1800,
  });
  await post("/inventory/adjust", {
    store_id: store.id,
    product_id: product.id,
    quantity: "2",
    reason: "Synthetic opening stock",
  });
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Checkout", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: /Reload Test Tea/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Enable offline checkout" }).click();
  await expect(
    page.getByText("Offline checkout enabled on this device."),
  ).toBeVisible({ timeout: 25000 });
  await context.setOffline(true);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Offline checkout restored/)).toBeVisible({
    timeout: 15000,
  });
  await expect(
    page.getByRole("navigation").getByRole("button", { name: "Accounting" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: /Reload Test Tea/ }).click();
  await page.getByRole("button", { name: /Save provisional sale/ }).click();
  const saved = await page.evaluate(async () => {
    const catalog = localStorage.getItem("openbillx-offline-catalog-v1");
    const sales = await new Promise<unknown[]>((resolve, reject) => {
      const request = indexedDB.open("grove-provisional-sales");
      request.onsuccess = () => {
        const read = request.result
          .transaction("sales")
          .objectStore("sales")
          .getAll();
        read.onsuccess = () => {
          resolve(read.result);
          request.result.close();
        };
        read.onerror = () => reject(read.error);
      };
    });
    return { catalog, sales };
  });
  expect(saved.catalog).toContain("ciphertext");
  expect(saved.catalog).not.toContain("Reload Test Tea");
  expect(saved.sales).toHaveLength(1);
  expect(saved.sales[0]).toHaveProperty("ciphertext");
  expect(JSON.stringify(saved.sales)).not.toContain(product.id);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(
    page.getByText("1 provisional sale on this device"),
  ).toBeVisible();
  const pendingCopy = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download provisional copy" }).click();
  const download = await pendingCopy;
  expect(download.suggestedFilename()).toBe("provisional-sale.txt");
  const stream = await download.createReadStream();
  let copy = "";
  for await (const chunk of stream) copy += chunk.toString();
  expect(copy).toContain("PROVISIONAL SALE");
  expect(copy).toContain("Waiting for server confirmation");
  expect(copy).not.toMatch(/example.test|receipt_token|customer_id|store_id/);
  await context.setOffline(false);
  const sync = page.getByRole("button", { name: "Sync now" });
  await expect(sync).toBeEnabled({ timeout: 15000 });
  await sync.click();
  await expect(page.getByText("1 provisional sale on this device")).toHaveCount(
    0,
  );
  const response = await page.request.get("/api/v1/invoices");
  expect(response.ok()).toBe(true);
  const invoices = await response.json();
  expect(invoices).toHaveLength(1);
  expect(invoices[0].total_minor).toBe(11800);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() =>
      localStorage.getItem("openbillx-offline-catalog-v1"),
    ),
  ).toBeNull();
});
