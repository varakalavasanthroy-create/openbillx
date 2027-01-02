import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("merchant checkout, offline replay, consumer claim and responsive accessibility", async ({
  page,
  context,
}) => {
  test.setTimeout(180000);
  const first = await page.goto("/");
  const policy = first!.headers()["content-security-policy"];
  const nonce = policy.match(/script-src [^;]*'nonce-([^']+)'/)?.[1];
  expect(nonce).toBeTruthy();
  expect(policy).not.toMatch(/script-src [^;]*'unsafe-inline'/);
  expect(
    await page
      .locator("script[nonce]")
      .first()
      .evaluate((el) => (el as HTMLScriptElement).nonce),
  ).toBe(nonce);
  const second = await page.request.get("/", {
    headers: { "Content-Security-Policy": "script-src 'nonce-injected'" },
  });
  const next = second.headers()["content-security-policy"];
  expect(next).toMatch(/script-src [^;]*'nonce-/);
  expect(next).not.toContain(nonce!);
  expect(next).not.toContain("nonce-injected");
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "New here? Create an account" })
    .click();
  // Exercise the period when the store is selected but its tax defaults are still loading.
  let releaseDefaults!: () => void;
  const ready = new Promise<void>((resolve) => {
    releaseDefaults = resolve;
  });
  await page.route("**/stores/*/preferences", async (route) => {
    await ready;
    await route.continue().catch(() => {}); // Overview may be cancelled on navigation.
  });
  const suffix = Date.now();
  await page.getByLabel("Your name").fill("Casey Test");
  await page.getByLabel("Business name").fill("Synthetic OpenBillX Store");
  await page.getByLabel("Email address").fill(`casey-${suffix}@example.test`);
  await page.getByLabel("Password").fill("Synthetic-password-2845");
  await page
    .getByRole("button", { name: "Create account", exact: false })
    .click();
  await expect(
    page.getByRole("heading", { name: "A good day to grow, Casey." }),
  ).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Products", exact: true })
    .click();
  await expect(page.getByText("Loading store preferences…")).toBeVisible();
  await expect(page.getByLabel("Product name", { exact: true })).toHaveCount(0);
  releaseDefaults();
  await page.getByLabel("Product name", { exact: true }).fill("Synthetic Tea");
  await page.getByLabel("SKU or barcode").fill("TEA");
  await page.getByLabel("Track average cost per store").check();
  await page.getByLabel("Unit price · INR").fill("100.01");
  await page.getByLabel("GST rate").fill("18");
  await page.getByRole("button", { name: "Add product", exact: true }).click();
  await expect(
    page.getByRole("cell", { name: "Synthetic Tea", exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Product", { exact: true })
    .selectOption({ label: "Synthetic Tea" });
  await page.getByLabel("Quantity change").fill("10");
  await page.getByLabel("Unit cost").fill("50.25");
  await page
    .getByLabel("Reason", { exact: true })
    .fill("Synthetic opening stock");
  await page.getByRole("button", { name: "Record adjustment" }).click();
  await expect(page.getByRole("cell", { name: "10.000" })).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Checkout" })
    .click();
  await page
    .getByRole("button", { name: "Synthetic Tea", exact: false })
    .click();
  await page.getByText("Device and warranty", { exact: true }).click();
  await page.getByLabel("Serial numbers", { exact: true }).fill("DEMO-01");
  await page
    .getByLabel("IMEI numbers", { exact: true })
    .fill("490154203237518");
  await page.getByLabel("Warranty months", { exact: true }).fill("12");
  await expect(
    page.getByRole("button", { name: "Record cash sale" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Record cash sale" }).click();
  await expect(
    page.getByText("Sale recorded. Your receipt is ready."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Share on WhatsApp" }),
  ).toBeVisible();
  const link = await page
    .getByRole("link", { name: "Open customer receipt" })
    .getAttribute("href");
  await page
    .getByRole("button", { name: "Synthetic Tea", exact: false })
    .click();
  await expect(
    page.getByRole("button", { name: "Record cash sale" }),
  ).toBeEnabled();
  const anonymousContext = await context.browser()!.newContext();
  const anonymousPage = await anonymousContext.newPage();
  await anonymousPage.goto("http://localhost:3000" + link);
  await expect(anonymousPage.getByText(/12 months warranty/)).toBeVisible();
  await anonymousPage.getByLabel("Print width").selectOption("58");
  const pdf = anonymousPage.getByRole("link", { name: /Download PDF/ });
  await expect(pdf).toHaveAttribute("href", /pdf\?format=58mm$/);
  await anonymousPage
    .getByRole("button", { name: "Save to my wallet" })
    .click();
  await expect(anonymousPage.getByText("Sign in required")).toBeVisible();
  await expect(
    anonymousPage.getByRole("heading", { name: "Synthetic OpenBillX Store" }),
  ).toBeVisible();
  await anonymousContext.close();
  await context.setOffline(true);
  await expect(
    page.getByRole("button", { name: "Save provisional sale" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Save provisional sale" }).click();
  await expect(
    page.getByText("1 provisional sale on this device"),
  ).toBeVisible();
  await context.setOffline(false);
  await page.getByRole("button", { name: "Sync now", exact: true }).click();
  await expect(page.getByText("1 provisional sale on this device")).toHaveCount(
    0,
  );
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Overview", exact: true })
    .click();
  await expect(page.getByText("₹236.02", { exact: true })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: "docs/quality/merchant-desktop.png",
    fullPage: true,
  });
  const desktop = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa"])
    .analyze();
  expect(
    desktop.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: "docs/quality/merchant-mobile.png",
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  const mobile = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa"])
    .analyze();
  expect(
    mobile.violations.map((v) => ({
      id: v.id,
      nodes: v.nodes.map((n) => n.target),
    })),
  ).toEqual([]);
  await page.goto(link!);
  await expect(
    page.getByRole("heading", { name: "Synthetic OpenBillX Store" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Save to my wallet" }).click();
  await expect(page.getByText("Saved to your wallet.")).toBeVisible();
  await page.getByRole("link", { name: "Open workspace or sign in" }).click();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "My wallet" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Synthetic OpenBillX Store" }),
  ).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Invoices", exact: true })
    .click();
  page.on("dialog", (dialog) => dialog.accept("Synthetic return"));
  await page
    .getByRole("button", { name: "Refund", exact: true })
    .first()
    .click();
  await expect(page.getByRole("cell", { name: "Fully returned" })).toBeVisible({
    timeout: 25000,
  });
  await expect(
    page.getByText(
      "Return recorded and stock restored. Check payout status under Returns.",
    ),
  ).toBeVisible({ timeout: 25000 });
  await page.getByText("Returns and payouts").first().click();
  await page.getByLabel("Till reference").fill("Till 42");
  await page.getByRole("button", { name: "Start cash payout" }).click();
  await page.getByLabel("Payout slip reference").fill("Slip 42");
  await page.getByLabel(/I handed/).check();
  await page.getByRole("button", { name: "Confirm cash paid" }).click();
  await expect(page.getByText("Cash payout recorded.")).toBeVisible({
    timeout: 25000,
  });
  await expect(page.getByText("Cash paid · ₹118.01")).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Accounting", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Trial balance · INR" }),
  ).toBeVisible();
});
