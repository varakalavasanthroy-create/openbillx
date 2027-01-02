import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

test("wallet items, coverage and confirmed renewals stay private across reloads", async ({
  page,
}) => {
  const messages: string[] = [];
  page.on("pageerror", (error) => messages.push(error.message));
  for (const [path, data] of [
    [
      "/auth/register",
      {
        name: "Test buyer",
        email: randomUUID() + "@example.test",
        password: randomUUID(),
      },
    ],
    [
      "/wallet",
      {
        merchant: "Green Tea Market",
        amount_minor: 151,
        currency: "INR",
        purchased_on: "2025-06-01",
      },
    ],
  ] as const) {
    const created = await page.request.post("/api/v1" + path, {
      data,
      headers: { Origin: "http://localhost:3000" },
    });
    expect(created.ok()).toBeTruthy();
  }
  await page.goto("/");
  const wallet = async () => {
    await page.getByRole("button", { name: "My wallet", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Green Tea Market" }),
    ).toBeVisible();
    await page.getByText("Items, returns and warranties").click();
  };
  await wallet();
  const card = page.locator("article.wallet-card").first();
  await card.getByLabel(/Private tags/).fill("Kitchen, Gifts");
  await card.getByRole("button", { name: "Add purchase item" }).click();
  await card.getByLabel("Item 1", { exact: true }).fill("Teacup");
  await card.getByRole("button", { name: "Save purchase details" }).click();
  await card.getByText("Record a warranty").click();
  await card.getByLabel("Covered through").fill("2031-06-01");
  await card.getByLabel("Serial number").fill("Fixture A");
  await card.getByLabel("I checked these details").check();
  await card.getByRole("button", { name: "Save warranty" }).click();
  await expect(card.getByText(/Through 2031-06-01/)).toBeVisible();
  await page.getByText(/Subscriptions \(/).click();
  await page.getByText("Add a subscription").click();
  const panel = page.locator(".renewal");
  await panel.getByLabel("Subscription merchant").fill("Tea delivery");
  await panel.getByLabel("Renewal amount").fill("17.50");
  await panel.getByLabel("Next renewal").fill("2032-01-31");
  await panel.getByLabel("I checked these details").check();
  await panel.getByLabel("Remind me in my wallet").check();
  await panel.getByRole("button", { name: "Save subscription" }).click();
  await panel.getByRole("button", { name: "Advance one renewal" }).click();
  await expect(panel.getByText(/monthly · 2032-02-29/)).toBeVisible();
  await page.reload();
  await wallet();
  await expect(card.getByLabel(/Private tags/)).toHaveValue("Kitchen, Gifts");
  await card.getByText("Edit warranty").click();
  await expect(card.getByLabel("Serial number").first()).toHaveValue(
    "Fixture A",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  expect(messages).toEqual([]);
});
