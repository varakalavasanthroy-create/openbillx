import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("an owner can disable the kitchen, paginate the wallet and split an expense", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const post = async (path: string, data: Record<string, unknown>) => {
    const result = await page.request.post("/api/v1" + path, {
      data,
      headers: { Origin: "http://localhost:3000" },
    });
    expect(result.ok()).toBeTruthy();
  };
  await post("/auth/register", {
    name: "Merchant",
    email: "owner-" + Date.now() + "@example.test",
    password: randomUUID(),
    business: "Sample business",
  });
  for (let i = 1; i <= 13; i++) {
    await post("/wallet", {
      merchant: "Purchase " + i,
      amount_minor: i * 100,
      currency: "INR",
      purchased_on: "2026-01-" + String(i).padStart(2, "0"),
    });
  }
  await page.goto("/");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await page.getByText("Review a sales or demand estimate").click();
  await button("Calculate estimate").click();
  await expect(page.getByText(/Insufficient history/)).toBeVisible();
  await button("Settings").click();
  await page.getByRole("link", { name: "Open administration" }).click();
  const kitchen = page.getByRole("switch", { name: "Restaurant and kitchen" });
  await expect(kitchen).toBeChecked();
  await kitchen.click();
  await expect(kitchen).not.toBeChecked();
  await page.reload();
  await expect(kitchen).not.toBeChecked();
  await page.getByRole("link", { name: /Back to OpenBillX/ }).click();
  await button("Checkout").click();
  await expect(
    page.getByRole("heading", { name: "Choose your items" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Kitchen" })).toHaveCount(0);
  await button("My wallet").click();
  const first = page.getByRole("heading", { name: "Purchase 1", exact: true });
  await button("Next receipts").click();
  await expect(first).toBeVisible();
  await button("Previous receipts").click();
  await expect(first).toHaveCount(0);
  await page.getByText("Filter and sort receipts").click();
  await page.getByLabel("Maximum amount").fill("1.00");
  await button("Apply filters").click();
  await expect(
    page.getByText("Enter one currency code to compare amounts."),
  ).toBeVisible();
  await page.getByLabel("Currency code").fill("INR");
  await button("Apply filters").click();
  await expect(first).toBeVisible();
  await expect(page.locator(".wallet-card")).toHaveCount(1);
  await page.getByText("Split this expense").click();
  await page.getByLabel("Participant names, separated by commas").fill("A, B");
  await page.getByLabel("Included tax (optional)").fill("0.10");
  await page.getByLabel("Included tip (optional)").fill("0.20");
  await button("Save split").click();
  await expect(page.getByText(/Personal tax share/)).toHaveCount(2);
  await expect(page.getByText(/Tip share/)).toHaveCount(2);
  await button("Mark settled · A").click();
  await expect(page.getByText(/Outstanding ₹0.50/)).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  expect(errors).toEqual([]);
});
