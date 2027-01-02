import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { existsSync } from "node:fs";
import { spawn } from "node:child_process";

test("local synthetic collections require consent and ignore late results after withdrawal", async ({
  page,
  context,
}) => {
  test.setTimeout(120_000);
  const origin = "http://127.0.0.1:8118";
  const python = existsSync(".venv/bin/python") ? ".venv/bin/python" : "python";
  const server = spawn(python, ["integrations/account-aggregator/server.py"], {
    stdio: ["ignore", "ignore", "inherit"],
  });
  try {
    await expect
      .poll(
        async () => {
          if (server.exitCode !== null)
            throw new Error("Demo exited during startup");
          return fetch(origin)
            .then((r) => r.ok)
            .catch(() => false);
        },
        { timeout: 30_000 },
      )
      .toBe(true);
    const external: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).origin !== origin)
        external.push(request.method());
    });
    await page.goto(origin);
    const approve = page.getByRole("button", { name: "Allow sample access" });
    await expect(approve).toBeEnabled();
    const refresh = page.getByRole("button", { name: "Refresh statement" });
    const withdraw = page.getByRole("button", { name: "Withdraw all access" });
    const notice = page.getByRole("status");
    await approve.click();
    await expect(
      page.getByRole("checkbox", { name: "Account A", exact: true }),
    ).toBeFocused();
    await page.keyboard.press("Space");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Space");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await expect(approve).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(refresh).toBeVisible();
    await context.setOffline(true);
    await refresh.click();
    await expect(notice).toContainText("Offline");
    await context.setOffline(false);
    await refresh.click();
    await expect(notice).toContainText("2 matched · 2 exceptions");
    await expect(page.locator("article")).toHaveCount(4);
    await expect(page.getByText("Amount differs")).toBeVisible();
    await expect(page.getByText("No collection")).toBeVisible();
    const mark = page.getByRole("button", { name: "Mark T101 reviewed" });
    await mark.click();
    await expect(page.getByText("Reviewed", { exact: true })).toBeVisible();
    for (const width of [390, 1280]) {
      await page.setViewportSize({ width, height: 844 });
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      const audit = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect(audit.violations.map((v) => v.id)).toEqual([]);
    }
    await page.getByRole("button", { name: "Remove account A" }).click();
    await expect(page.locator("article")).toHaveCount(0);
    await refresh.click();
    await expect(page.locator("article")).toHaveCount(2);
    await expect(page.getByText("Account A · T101")).toHaveCount(0);
    let resume!: () => void;
    const hold = new Promise<void>((resolve) => {
      resume = resolve;
    });
    let acquired!: () => void;
    const fetched = new Promise<void>((resolve) => {
      acquired = resolve;
    });
    await page.route("**/api/review/refresh", async (route) => {
      const response = await route.fetch();
      acquired();
      await hold;
      await route.fulfill({ response });
    });
    await refresh.click();
    await fetched;
    try {
      await withdraw.click();
      await expect(approve).toBeVisible();
      await expect(notice).toContainText("Results cleared");
    } finally {
      const returned = page.waitForResponse("**/api/review/refresh");
      resume();
      await returned;
    }
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    await expect(page.locator("article")).toHaveCount(0);
    await expect(refresh).toHaveCount(0);
    await expect(page.locator("#state")).toHaveText("Withdrawn");
    expect(external).toEqual([]);
  } finally {
    server.kill("SIGTERM");
  }
});
