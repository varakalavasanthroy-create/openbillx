import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("compare issued sales, inspect matching lines and download the entire filtered report", async ({
  page,
}) => {
  test.setTimeout(120000);
  async function post(path: string, data: unknown) {
    const response = await page.request.post("/api/v1" + path, {
      headers: {
        Origin: "http://localhost:3000",
        "Idempotency-Key": crypto.randomUUID(),
      },
      data,
    });
    expect(response.ok(), await response.text()).toBe(true);
    return response.json();
  }
  await post("/auth/register", {
    name: "Reporting",
    business: "Report sample",
    email: "compare-" + crypto.randomUUID() + "@example.test",
    password: "Synthetic-browser-workflow-42",
  });
  const [store] = await (await page.request.get("/api/v1/stores")).json();
  const other = await post("/stores", { name: "Second branch" });
  let first;
  for (const [branch, sku, price, n] of [
    [store, "RC-1", 250, 11],
    [other, "TEA", 100, 1],
  ] as const) {
    const item = await post("/products", {
      name: sku + " sample",
      sku,
      price_minor: price,
    });
    await post("/inventory/adjust", {
      product_id: item.id,
      store_id: branch.id,
      reason: "Opening",
      quantity: "20",
    });
    for (let i = 0; i < n; i++) {
      const invoice = await post("/pos/checkout", {
        store_id: branch.id,
        tender: "cash",
        lines: [{ product_id: item.id, quantity: "1" }],
      });
      first ??= invoice;
    }
  }
  // The first store response must not remount a panel the operator just opened.
  let releaseStores!: () => void;
  const pendingStores = new Promise<void>((resolve) => {
    releaseStores = resolve;
  });
  await page.route("**/api/v1/stores", async (route) => {
    await pendingStores;
    await route.continue();
  });
  const starting = page.waitForRequest("**/api/v1/stores");
  await page.goto("/");
  await starting;
  const toggle = page.getByText("Compare issued sales", { exact: true });
  await expect(toggle).toHaveCount(0);
  releaseStores();
  await page.route(/\/reports\/issued-lines(\?|$)/, (route) => route.abort(), {
    times: 1,
  });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Retry issued sales" }).click();
  const comparison = page.getByRole("region", {
    name: "Issued sales comparison",
  });
  await expect(comparison).toContainText("₹28.50");
  const grouping = page.getByRole("combobox", {
    name: "Group issued sales by",
  });
  await grouping.selectOption("store_id");
  await expect(comparison).toContainText("Second branch");
  await grouping.selectOption("sku");
  await expect(comparison).toContainText("₹27.50");
  // Placeholder text is missed by some automated contrast scans.
  const filter = page.getByLabel("Exact SKU");
  const contrast = await filter.evaluate((input) => {
    function luminance(rgb: string) {
      const channels = rgb.match(/^rgb\((\d+), (\d+), (\d+)\)$/);
      if (!channels) throw new Error("Expected an opaque sRGB color");
      const [r, g, b] = channels.slice(1).map((value) => {
        const v = Number(value) / 255;
        return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }
    const control = getComputedStyle(input);
    const hint = getComputedStyle(input, "::placeholder");
    const white = luminance(control.backgroundColor);
    const ratio = (color: string) => (white + 0.05) / (luminance(color) + 0.05);
    return {
      opacity: hint.opacity,
      placeholder: ratio(hint.color),
      border: ratio(control.borderTopColor),
    };
  });
  expect(contrast.opacity).toBe("1");
  expect(contrast.placeholder).toBeGreaterThanOrEqual(4.5);
  expect(contrast.border).toBeGreaterThanOrEqual(3);
  await filter.fill("RC-1");
  await page.getByRole("button", { name: "Apply SKU" }).click();
  await expect(comparison).toContainText("₹27.50");
  await grouping.selectOption("sku");
  await expect(comparison).not.toContainText("TEA");
  await page.getByRole("button", { name: "Invoices for RC-1" }).click();
  const detail = page.getByRole("region", { name: "Matching invoice lines" });
  await expect(detail.getByRole("row")).toHaveCount(11);
  await page.getByRole("button", { name: "Next lines" }).click();
  await expect(detail.getByRole("row")).toHaveCount(2);
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  // The row label and gross amount must fit together on a narrow screen.
  const gross = comparison.getByRole("cell", { name: "₹27.50" });
  await expect(gross).toBeVisible();
  expect(
    await gross.evaluate(
      (cell) =>
        cell.getBoundingClientRect().right <=
        cell.closest('[role="region"]')!.getBoundingClientRect().right,
    ),
  ).toBe(true);
  const exportButton = page.getByRole("button", {
    name: "Export all matching lines",
  });
  const pending = page.waitForEvent("download");
  await exportButton.click();
  const csv = await readFile(await (await pending).path(), "utf8");
  expect(csv.trim().split("\n")).toHaveLength(12);
  expect(csv).toContain(first.number);
  expect(csv).not.toContain("TEA");
  for (const format of ["JSON", "PDF"]) {
    const ready = page.waitForEvent("download");
    await page
      .getByRole("button", { name: "Export " + format, exact: true })
      .click();
    const body = await readFile(await (await ready).path());
    if (format === "JSON") {
      const lines = JSON.parse(body.toString("utf8"));
      expect(lines).toHaveLength(11);
      expect(lines.every((row: { sku: string }) => row.sku === "RC-1")).toBe(
        true,
      );
    } else expect(body.subarray(0, 5).toString()).toBe("%PDF-");
  }
  await page.route(
    "**/api/v1/reports/issued-lines.csv?*",
    (route) => route.fulfill({ status: 403 }),
    { times: 1 },
  );
  await exportButton.click();
  await expect(page.getByText(/Export failed/)).toBeVisible();
  await expect(detail).toHaveCount(0);
  await page.getByRole("button", { name: "Retry issued sales" }).click();
  await expect(comparison).toContainText("₹27.50");
  await page
    .getByRole("combobox", { name: "Store", exact: true })
    .selectOption(other.id);
  await page.getByText("Filter sales by date or store").click();
  await page.getByLabel("Issued from").fill(first.snapshot.issued_on);
  await page.getByLabel("Issued through").fill(first.snapshot.issued_on);
  await page.getByLabel("Current store only").check();
  await page.getByRole("button", { name: "Apply filters" }).click();
  await toggle.click();
  await expect(comparison).toContainText("₹1.00");
  await expect(comparison).not.toContainText("₹27.50");
});
