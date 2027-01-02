import { expect, test } from "@playwright/test";

test("merchant kitchen, private split, deadline and recovery key", async ({
  page,
}) => {
  test.setTimeout(180000);
  const password = "Synthetic-control-test-password";
  const email = "controls-" + Date.now() + "@example.test";
  async function post(path: string, data: unknown) {
    const response = await page.request.post("/api/v1" + path, {
      data,
      headers: { Origin: "http://localhost:3000" },
    });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  }
  const nav = (name: string) =>
    page
      .getByRole("navigation")
      .getByRole("button", { name, exact: true })
      .click();
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await post("/auth/register", {
    email,
    password,
    name: "Test Cook",
    business: "Test kitchen",
  });
  const [store] = await (await page.request.get("/api/v1/stores")).json();
  const product = await post("/products", {
    sku: "RICE",
    name: "Steamed rice",
    price_minor: 15001,
    tax_bps: 0,
  });
  await post("/inventory/adjust", {
    store_id: store.id,
    product_id: product.id,
    quantity: "10",
    reason: "Opening stock",
  });
  await post("/wallet", {
    merchant: "Test tickets",
    amount_minor: 15001,
    purchased_on: "2026-01-01",
    return_until: "2030-02-15",
  });
  await page.goto("/");
  await nav("Checkout");
  await page.getByRole("button", { name: /Steamed rice/ }).click();
  await page.getByText("Table tickets and split checks").click();
  await page.getByLabel("Table name").fill("Garden");
  await button("Send cart to kitchen");
  await expect(page.getByText("Table Garden · open")).toBeVisible();
  await button("Preview guest shares");
  await expect(page.getByText(/Provisional shares/)).toContainText("75.01");
  for (const state of ["preparing", "ready", "served"])
    await button("Mark " + state);
  await expect(
    page.getByText("No active tickets for this store."),
  ).toBeVisible();
  await nav("My wallet");
  await page.getByText("Add or update a reminder").click();
  await button("Save reminder");
  await expect(
    page.getByText("Test tickets · return · upcoming"),
  ).toBeVisible();
  await button("Remove return reminder");
  await expect(page.getByText("Test tickets · return · upcoming")).toHaveCount(
    0,
  );
  await page.getByText("Split this expense").click();
  await page.getByLabel(/Participant names/).fill("Asha, Ravi");
  await button("Save split");
  await button("Mark settled · Asha");
  await expect(page.getByText(/Asha settled/)).toBeVisible();
  await page.reload();
  await nav("My wallet");
  await page.getByText("Split this expense").click();
  await button("Reopen · Asha");
  await expect(page.getByText(/Asha reopened/)).toBeVisible();
  await nav("Settings");
  await page.getByText("Password recovery key", { exact: true }).click();
  await page
    .getByLabel("Verify your password")
    .filter({ visible: true })
    .fill(password);
  await button("Generate recovery key");
  await expect(page.getByText(/Save your recovery key offline/)).toBeVisible();
  await button("I saved them");
  await expect(page.getByText(/Save your recovery key offline/)).toHaveCount(0);
});
