import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("scan, discount, practise, hold, validate and issue once before reconciling", async ({
  page,
}) => {
  test.setTimeout(120000);
  async function post(path: string, data: unknown) {
    const response = await page.request.post("/api/v1" + path, {
      headers: {
        Origin: "http://localhost:3000",
        "Idempotency-Key": crypto.randomUUID(),
      },
      data,
    });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  }
  await post("/auth/register", {
    name: "Till",
    business: "Checkout checks",
    email: "till-" + crypto.randomUUID() + "@example.test",
    password: "Synthetic-browser-workflow-42",
  });
  const [store] = await (await page.request.get("/api/v1/stores")).json();
  const product = await post("/products", {
    name: "Black tea",
    sku: "T1",
    barcode: "124350123",
    tax_bps: 1800,
    price_minor: 10000,
  });
  await post("/inventory/adjust", {
    store_id: store.id,
    product_id: product.id,
    quantity: "2",
    reason: "Opening",
  });
  await page.goto("/");
  const navigate = async (name: string) =>
    page
      .getByRole("navigation")
      .getByRole("button", { name, exact: true })
      .click();
  await navigate("Settings");
  await page.getByText("Confirm seller details before the first sale").click();
  await page.getByLabel("Billing location").fill("Central counter");
  await page.getByLabel("Seller address").fill("Synthetic street");
  await page.getByLabel("Seller GSTIN").fill("36ABCDE1234F1Z1");
  await page.getByLabel(/I verified these details/).check();
  await page.getByRole("button", { name: "Save billing identity" }).click();
  await expect(page.getByText(/Billing identity locked/)).toBeVisible();
  await navigate("Checkout");
  await expect(page.getByRole("button", { name: /Black tea/ })).toBeEnabled();
  await page.keyboard.press("Alt+f");
  await expect(page.getByLabel("Search catalog")).toBeFocused();
  await page.keyboard.type("124350123");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Alt+q");
  await expect(page.getByLabel("Quantity for Black tea")).toBeFocused();
  await page.getByLabel("Discount for Black tea").fill("10");
  await expect(page.locator(".total")).toContainText("106.20");
  await page
    .getByRole("combobox", { name: "Payment", exact: true })
    .selectOption("practice");
  await page.getByRole("button", { name: "Run practice checkout" }).click();
  await expect(page.getByText(/Sandbox total/)).toBeVisible();
  expect(
    await (await page.request.get("/api/v1/invoices")).json(),
  ).toHaveLength(0);
  await page
    .getByRole("combobox", { name: "Payment", exact: true })
    .selectOption("cash");
  await page.getByRole("button", { name: "Hold current basket" }).click();
  await page.getByRole("button", { name: "Validate basket" }).click();
  await expect(page.locator(".held-sale")).toContainText("106.20");
  await page.reload();
  if (!(await page.getByRole("heading", { name: "Held baskets" }).count()))
    await navigate("Checkout");
  await page.getByRole("button", { name: "Confirm cash and issue" }).click();
  await expect(page.getByText("Receipt ready", { exact: true })).toBeVisible();
  expect(
    await (await page.request.get("/api/v1/invoices")).json(),
  ).toHaveLength(1);
  await navigate("Accounting");
  await page.getByRole("button", { name: "View books" }).click();
  await expect(page.getByText(/Debits equal credits/)).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Journal lines" }),
  ).toContainText("106.20");
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export books CSV" }).click();
  const file = await downloaded;
  expect(await readFile(await file.path(), "utf8")).toContain("invoice:");
});
