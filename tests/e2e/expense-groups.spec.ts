import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("split, export and revoke a private wallet snapshot", async ({
  page,
  browser,
}) => {
  const ownerEmail = randomUUID() + "@example.test";
  const guestEmail = randomUUID() + "@example.test";
  const guest = await browser.newPage({
    baseURL: "http://localhost:3000",
    viewport: { width: 390, height: 844 },
  });
  const errors: string[] = [];
  const button = (p: Page, name: string) =>
    p.getByRole("button", { name, exact: true });
  const register = async (p: Page, email: string) => {
    p.on("pageerror", (e) => errors.push(e.message));
    const r = await p.request.post("/api/v1/auth/register", {
      headers: { Origin: "http://localhost:3000" },
      data: { name: "Member", email, password: randomUUID() },
    });
    expect(r.ok()).toBeTruthy();
    await p.goto("/");
    await button(p, "Budgets").click();
  };
  try {
    await register(page, ownerEmail);
    await page.getByLabel("Merchant name", { exact: true }).fill("Tea shop");
    await page.getByLabel("Assign category").fill("Drinks");
    await button(page, "Save category rule").click();
    await expect(button(page, "Remove rule")).toBeVisible();
    await page.getByText("Invite a member", { exact: true }).click();
    await page.getByLabel("Group name").fill("Family");
    await page.getByLabel("Member nickname").fill("Taylor");
    await page.getByLabel("Member email").fill(guestEmail);
    await button(page, "Create invitation").click();
    const code = await page.locator(".expense-box code").innerText();
    await register(guest, guestEmail);
    await guest.getByText("Join with a code").click();
    await guest.getByLabel("Invitation code").fill(code);
    await button(guest, "Join group").click();
    await expect(button(guest, "Leave group")).toBeVisible();
    await button(page, "My wallet").click();
    await page.getByLabel("Merchant", { exact: true }).fill("Tea shop");
    await page.getByLabel("Purchase date", { exact: true }).fill("2026-04-05");
    await page.getByLabel("Total · two decimal places").fill("1.01");
    await page
      .getByLabel("Notes · optional", { exact: true })
      .fill("Private detail");
    await page
      .locator("form")
      .filter({ has: page.getByLabel("Total · two decimal places") })
      .getByRole("button")
      .click();
    await expect(page.locator(".wallet-card")).toContainText("Drinks");
    await page.getByText("Allocate or share").click();
    for (const [index, category] of ["Food", "Travel"].entries()) {
      await page
        .getByLabel("Category " + (index + 1), { exact: true })
        .fill(category);
      await page
        .getByLabel("Percentage " + (index + 1), { exact: true })
        .fill("50");
    }
    await button(page, "Save allocation").click();
    await expect(page.getByText("Allocation saved.")).toBeVisible();
    await page
      .getByLabel("Share a snapshot with")
      .selectOption({ label: "Family · Taylor" });
    await page.getByRole("checkbox", { name: "Merchant", exact: true }).check();
    await button(page, "Share selected fields").click();
    await expect(page.getByText(/Snapshot shared/)).toBeVisible();
    await button(guest, "Refresh groups").click();
    await expect(
      guest.locator(".expense-entry").filter({ hasText: "Tea shop" }),
    ).toBeVisible();
    await expect(guest.getByText("Private detail")).toHaveCount(0);
    await expect(guest.getByText(/Original amount/)).toHaveCount(0);
    expect(
      await guest.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBeTruthy();
    await button(page, "Budgets").click();
    await page.getByLabel("Report month").fill("2026-04");
    await button(page, "Show spending").click();
    await expect(page.locator(".expense-chart")).toContainText("0.51");
    const downloaded = page.waitForEvent("download");
    await page.getByText("Download monthly CSV").click();
    expect((await downloaded).suggestedFilename()).toBe(
      "expenses-2026-04-INR.csv",
    );
    await button(page, "Revoke snapshot").click();
    await expect(button(page, "Revoke snapshot")).toHaveCount(0);
    await button(guest, "Refresh groups").click();
    await expect(guest.getByText("Tea shop")).toHaveCount(0);
    expect(errors).toEqual([]);
  } finally {
    await guest.close();
  }
});
