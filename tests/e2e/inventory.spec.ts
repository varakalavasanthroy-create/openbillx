import { expect, test } from "@playwright/test";

test("inventory balances, movement history and costs stay with the selected store", async ({
  page,
}) => {
  test.setTimeout(120000);
  async function post(path: string, data: unknown) {
    const response = await page.request.post("/api/v1" + path, {
      headers: { Origin: "http://localhost:3000" },
      data,
    });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  }
  await post("/auth/register", {
    name: "Operator",
    business: "Inventory sample",
    email: "stock-" + crypto.randomUUID() + "@example.test",
    password: "Synthetic-browser-workflow-42",
  });
  const [store] = await (await page.request.get("/api/v1/stores")).json();
  const other = await post("/stores", { name: "Another branch" });
  const rice = await post("/products", {
    name: "Rice",
    unit: "kg",
    sku: "RC-1",
    track_cost: true,
    price_minor: 250,
  });
  for (let n = 0; n < 11; n++)
    await post("/inventory/adjust", {
      product_id: rice.id,
      store_id: store.id,
      reason: "Delivery number " + n,
      quantity: "1.250",
      unit_cost_minor: 200,
    });
  const tea = await post("/products", {
    name: "Tea",
    sku: "TEA",
    price_minor: 100,
  });
  await post("/inventory/adjust", {
    product_id: tea.id,
    store_id: store.id,
    reason: "Opening tea",
    quantity: "5",
  });

  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Inventory", exact: true })
    .click();
  const select = page.getByRole("combobox", { name: "Store", exact: true });
  await select.selectOption(store.id);
  const details = page.getByText("Review product balances and movements", {
    exact: true,
  });
  await details.click();
  const balances = page.getByRole("region", { name: "Stock by product" });
  await expect(balances).toContainText("13.750 kg");
  await expect(balances).toContainText("₹27.50");
  await expect(balances).toContainText("Uncosted");
  await page
    .getByRole("searchbox", { name: "Find by name or SKU" })
    .fill("rc-1");
  await expect(balances).not.toContainText("Uncosted");

  await page.route("**/api/v1/inventory/history?*", (route) => route.abort(), {
    times: 1,
  });
  await page.getByRole("button", { name: "Movements for RC-1" }).click();
  await page.getByRole("button", { name: "Retry history" }).click();
  const history = page.getByRole("region", { name: "Stock movements" });
  await expect(history).toContainText("Delivery number 10");
  await expect(history).toContainText("₹2.50");
  await expect(history).not.toContainText("Delivery number 0");
  await page.getByRole("button", { name: "Older movements" }).click();
  await expect(history).toContainText("Delivery number 0");
  await expect(history).not.toContainText("Delivery number 10");
  await page.getByRole("button", { name: "Newer movements" }).click();
  await expect(history).toContainText("Delivery number 10");

  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await select.selectOption(other.id);
  await details.click();
  await expect(
    page.getByText("No stock movements recorded at this store."),
  ).toBeVisible();
  await expect(history).toHaveCount(0);
  await expect(page.getByText("₹27.50", { exact: true })).toHaveCount(0);
});
