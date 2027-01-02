/** Check installation eligibility and private wallet behavior on a loopback test build. */
import { chromium } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
const base = new URL(process.argv[2] || "http://localhost:3000");
assert(["localhost", "127.0.0.1"].includes(base.hostname));
const context = await chromium.launchPersistentContext("", {
  baseURL: base.origin,
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await context.newPage();
  page.setDefaultTimeout(60000);
  const register = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: base.origin },
    data: {
      name: "Test member",
      email: randomUUID() + "@example.test",
      password: randomUUID(),
    },
  });
  assert.equal(register.status(), 201);
  const receipt = await page.request.post("/api/v1/wallet", {
    headers: { Origin: base.origin },
    data: {
      merchant: "Wallet test shop",
      amount_minor: 100,
      currency: "INR",
      purchased_on: "2026-01-01",
    },
  });
  assert.equal(receipt.status(), 201);
  await page.goto("/");
  await page.getByRole("button", { name: "My wallet", exact: true }).click();
  await page.getByRole("heading", { name: "Wallet test shop" }).waitFor();
  const code = page.getByLabel("One-time code from the merchant");
  await code.focus();
  await page.keyboard.press("Tab");
  assert.equal(
    await page.evaluate(() => document.activeElement.textContent),
    "Link rewards",
  );
  const session = await context.newCDPSession(page);
  await session.send("Page.enable");
  const { installabilityErrors } = await session.send(
    "Page.getInstallabilityErrors",
  );
  const { data } = await session.send("Page.getAppManifest");
  assert.equal(JSON.parse(data).display, "standalone");
  const report = {
    synthetic: true,
    browser: context.browser().version(),
    installation_errors: installabilityErrors.map((error) => error.errorId),
    rewards_keyboard: true,
    widths: [],
  };
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    const scan = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa"])
      .analyze();
    report.widths.push({
      width,
      overflow: await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      ),
      violations: scan.violations.map((row) => ({
        id: row.id,
        targets: row.nodes.map((n) => n.target),
      })),
    });
  }
  const privateEntries = await page.evaluate(async () => {
    await navigator.serviceWorker.register("/offline-sw.js");
    await navigator.serviceWorker.ready;
    for (const route of ["/api/v1/wallet", "/api/v1/rewards"]) {
      const response = await fetch(route);
      if (
        !response.ok ||
        !response.headers.get("cache-control")?.includes("no-store")
      )
        throw new Error("Unprotected wallet response");
    }
    const urls = [];
    for (const name of await caches.keys())
      for (const entry of await (await caches.open(name)).keys())
        urls.push(new URL(entry.url).pathname);
    return urls.filter((x) => !x.startsWith("/_next/static/") && x !== "/")
      .length;
  });
  report.private_cache_entries = privateEntries;
  console.log(JSON.stringify(report, null, 2));
  assert.equal(privateEntries, 0);
  assert.deepEqual(report.installation_errors, []);
  for (const row of report.widths) {
    assert.equal(row.overflow, false);
    assert.deepEqual(row.violations, []);
  }
} finally {
  await context.close();
}
