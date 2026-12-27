/** A local positive/negative control. No page or package is fetched at runtime. */
import { chromium } from "playwright";
import { createRequire } from "node:module";
import assert from "node:assert/strict";
const require = createRequire(import.meta.url);
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ offline: true });
  const requests = [];
  page.on("request", (request) => requests.push(request.url()));
  const checks = [];
  for (const label of ["", "Save receipt"]) {
    await page.setContent(`<!doctype html><html lang="en"><title>Demo</title>
        <main><button>${label}</button><output></output></main></html>`);
    await page.locator("button").evaluate((el) => {
      el.addEventListener("click", () => {
        document.querySelector("output").textContent = "Saved";
      });
    });
    await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
    const violations = await page.evaluate(async () =>
      (await window.axe.run({ runOnly: ["button-name"] })).violations.map(
        (v) => v.id,
      ),
    );
    assert.deepEqual(violations, label ? [] : ["button-name"]);
    const button = page.getByRole("button", {
      name: "Save receipt",
      exact: true,
    });
    assert.equal(await button.count(), Number(Boolean(label)));
    if (label) {
      await page.keyboard.press("Tab");
      await page.keyboard.press("Enter");
      assert.equal(await page.locator("output").textContent(), "Saved");
    }
    checks.push({
      label: Boolean(label),
      violations,
      keyboard_exercised: Boolean(label),
    });
  }
  assert.deepEqual(requests, []);
  console.log(
    JSON.stringify(
      {
        playwright: require("playwright/package.json").version,
        chromium: browser.version(),
        axe: require("axe-core/package.json").version,
        network_requests: requests.length,
        checks,
      },
      null,
      2,
    ),
  );
} finally {
  await browser.close();
}
