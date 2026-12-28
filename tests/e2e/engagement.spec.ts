import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

test("owner reviews a campaign and a linked customer can withdraw and unlink", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const register = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      name: "Owner",
      business: "Kitchen Market",
      email: randomUUID() + "@example.test",
      password: randomUUID(),
    },
  });
  expect(register.ok()).toBeTruthy();
  await page.goto("/");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await button("Integrations").click();
  await button("Configure local messaging").click();
  await button("Authorize sandbox").click();
  await expect(button("Reauthorize sandbox")).toBeVisible();
  await button("Customers").click();
  const add = page
    .locator("section")
    .filter({
      has: page.getByRole("heading", { name: "Add customer", exact: true }),
    })
    .last();
  await add.getByLabel("Name", { exact: true }).fill("Kitchen buyer");
  await button("Add customer").click();
  page.once("dialog", (dialog) => dialog.accept());
  await button("Record consent").click();
  await expect(page.getByText("Consent choice recorded.")).toBeVisible();
  await page.getByLabel("Find by name, contact or tag").fill("Kitchen");
  await button("Find customer").click();
  await page.getByRole("button", { name: /Kitchen buyer ·/ }).click();
  await page.getByText("Link customer rewards").click();
  await page.getByLabel("I verified this customer in person").check();
  await button("Issue rewards code").click();
  const code = await page.locator(".reward-code").innerText();
  await button("Campaigns").click();
  await page.getByLabel("Campaign title").fill("Tea club");
  await page
    .getByLabel("Message", { exact: true })
    .fill("An invitation to tea");
  await button("Save campaign").click();
  await page.getByText("Review for local scheduling").click();
  await button("Freeze audience").click();
  await expect(page.getByText(/1 eligible ·/)).toBeVisible();
  await button("Schedule campaign").click();
  await button("Pause campaign").click();
  await expect(button("Resume campaign")).toBeVisible();
  await button("My wallet").click();
  await page.getByLabel("One-time code from the merchant").fill(code);
  await button("Link rewards").click();
  await button("Withdraw marketing").click();
  await expect(button("Allow marketing")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    page.getByRole("heading", { name: "Kitchen Market · 0 points" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  page.once("dialog", (dialog) => dialog.accept());
  await button("Remove rewards link").click();
  await expect(button("Remove rewards link")).toHaveCount(0);
  expect(errors).toEqual([]);
});
