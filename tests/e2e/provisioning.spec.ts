import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("business creation isolates paired devices and revocation denies the previous credential", async ({
  page,
}) => {
  test.setTimeout(120000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const registration = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      name: "Owner",
      email: "enroll-" + randomUUID() + "@example.test",
      password: randomUUID(),
      business: "Original shop",
    },
  });
  expect(registration.ok()).toBeTruthy();
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Settings" })
    .click();
  await page.getByText("Create a separate business", { exact: true }).click();
  await page.getByLabel("New organization").fill("Example group");
  await page.getByLabel("Business display name").fill("East shop");
  await page.getByLabel("First location").fill("Market road");
  await page
    .getByRole("button", { name: "Create business", exact: true })
    .click();
  const business = page.getByLabel("Business", { exact: true });
  await expect(business.locator("option")).toHaveCount(2);
  await business.selectOption({ label: "East shop" });
  await expect(
    page.getByLabel("Organization name", { exact: true }),
  ).toHaveValue("Example group");
  await page.getByLabel("Display name for new invoices").fill("East counter");
  await page.getByRole("button", { name: "Save business profile" }).click();
  await expect(business.locator("option:checked")).toHaveText("East counter");
  const manage = page.getByRole("button", {
    name: "Manage devices",
    exact: true,
  });
  await manage.click();
  await page.getByLabel("Device label").fill("Counter tablet");
  const location = page.getByLabel("Assigned location");
  await expect(location.locator("option")).toHaveCount(2);
  await location.selectOption({ label: "Market road" });
  await page
    .getByRole("button", { name: "Register device", exact: true })
    .click();
  const code = page.getByLabel("One-time pairing code");
  const token = await code.inputValue();
  const auth = await page.request.post("/api/v1/auth/device", {
    headers: { Authorization: "Bearer " + token },
  });
  expect(auth.status()).toBe(200);
  const credential = (await auth.json()).access_token;
  const store = () =>
    page.request.get("/api/v1/device/store", {
      headers: { Authorization: "Bearer " + credential },
    });
  expect((await (await store()).json()).store_name).toBe("Market road");
  await business.selectOption({ label: "Original shop" });
  await expect(code).toHaveCount(0);
  await manage.click();
  await expect(page.getByText("No devices registered.")).toBeVisible();
  await expect(page.getByText("Counter tablet")).toHaveCount(0);
  await business.selectOption({ label: "East counter" });
  await manage.click();
  await expect(page.getByText("Market road · active")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText("Counter tablet")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    ),
  ).toBeFalsy();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Issue new code" }).click();
  await expect(code).toBeVisible();
  expect((await store()).status()).toBe(401);
  const next = await code.inputValue();
  await page.getByRole("button", { name: "Hide pairing code" }).click();
  await expect(code).toHaveCount(0);
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Revoke device" }).click();
  await expect(page.getByText("Market road · revoked")).toBeVisible();
  const denied = await page.request.post("/api/v1/auth/device", {
    headers: { Authorization: "Bearer " + next },
  });
  expect(denied.status()).toBe(401);
  expect(errors).toEqual([]);
});
