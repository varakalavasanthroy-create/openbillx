import { test, expect } from "@playwright/test";

test("owner invites a cashier to one branch and can revoke access", async ({
  page,
  browser,
}) => {
  const suffix = Date.now();
  const email = "staff-" + suffix + "@example.test";
  const result = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      name: "Owner",
      email: "owner-" + suffix + "@example.test",
      business: "Branch tests",
      password: "Synthetic-branch-password",
    },
  });
  expect(result.ok()).toBeTruthy();
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Settings" })
    .click();
  await page.getByLabel("Store name").fill("East branch");
  await page.getByRole("button", { name: "Add store" }).click();
  await page.getByLabel("East branch").check();
  await page.getByLabel("New staff email").fill(email);
  await page.getByRole("button", { name: "Create invitation" }).click();
  const token = await page
    .getByLabel("Invitation code", { exact: true })
    .inputValue();
  const cashier = await browser.newPage();
  await cashier.goto("http://localhost:3000/");
  await cashier.getByRole("button", { name: /New here/ }).click();
  await cashier.getByLabel("Your name").fill("Cashier");
  await cashier.getByLabel("Staff invitation code").fill(token);
  await cashier.getByLabel("Email address").fill(email);
  await cashier.getByLabel("Password ·").fill("Synthetic-cashier-password");
  await cashier
    .getByRole("button", { name: "Create account", exact: false })
    .click();
  await expect(cashier.getByRole("navigation")).toBeVisible();
  const stores = await (
    await cashier.request.get("http://localhost:3000/api/v1/stores")
  ).json();
  expect(stores.map((store: { name: string }) => store.name)).toEqual([
    "East branch",
  ]);
  await page.reload();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Settings" })
    .click();
  const form = page.locator("form").filter({ hasText: email });
  await form.getByLabel("East branch").uncheck();
  page.once("dialog", (dialog) => dialog.accept());
  await form.getByRole("button", { name: "Save store access" }).click();
  await expect(page.getByText(/Store assignments saved/)).toBeVisible();
  expect(
    (await cashier.request.get("http://localhost:3000/api/v1/stores")).status(),
  ).toBe(403);
  await cashier.close();
});
