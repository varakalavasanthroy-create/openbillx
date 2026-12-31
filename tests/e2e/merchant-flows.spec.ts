import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

test("owner receives a pack, sells by barcode and reconciles a cash shift", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const res = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      name: "Owner",
      business: "Kitchen Market",
      email: randomUUID() + "@example.test",
      password: randomUUID(),
    },
  });
  expect(res.ok()).toBeTruthy();
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  const field = (name: string) => page.getByLabel(name, { exact: true });
  await click("Settings");
  await page
    .getByRole("combobox", { name: "Receipt language" })
    .selectOption("te");
  await page
    .getByRole("combobox", { name: "Receipt paper" })
    .selectOption("58");
  await field("Receipt footer").fill("Please reuse your bag");
  await field("Default tax for new products · %").fill("5");
  await click("Save store preferences");
  await expect(page.getByText(/Store preferences saved/)).toBeVisible();
  await click("Products");
  await expect(field("GST rate · %")).toHaveValue("5");
  await field("Product name").fill("Daisy milk");
  await field("SKU or barcode").fill("MILK");
  await field("Unit price · INR").fill("20");
  await page.getByText("Variants, packs and expiry").click();
  await field("Alternate barcode").fill("9080706050");
  await field("Inventory category").fill("Dairy");
  await field("Variant group").fill("Milk");
  await field("Variant option").fill("Whole");
  await field("Pack unit").fill("crate");
  await field("Base units per pack").fill("6");
  await page.getByLabel("Track batches").check();
  await click("Add product");
  await expect(page.getByText(/Product added/)).toBeVisible();
  await field("Product").selectOption({ label: "Daisy milk" });
  await page.getByLabel("Quantity change").fill("1");
  await page.getByLabel("Pack unit ·").fill("crate");
  await page.getByText("Batch details").click();
  await field("Batch code").fill("DAIRY-A");
  await field("Expiry date").fill("2099-10-16");
  await field("Reason").fill("Opening crate");
  await click("Record adjustment");
  await expect(page.getByRole("cell", { name: "6.000" })).toBeVisible();
  let registerReads = 0;
  page.on("request", (request) => {
    if (
      request.method() === "GET" &&
      new URL(request.url()).pathname.endsWith("/register-shifts")
    )
      registerReads++;
  });
  await click("Checkout");
  await page.getByText(/Cash register ·/).click();
  await field("Register name").fill("Lane 6");
  await field("Opening cash · INR").fill("100");
  await expect(field("Register name")).toHaveValue("Lane 6");
  expect(registerReads).toBe(1);
  await click("Open shift");
  await expect(page.getByText("Close Lane 6")).toBeVisible();
  await page.getByPlaceholder("Product name or SKU").fill("9080706050");
  await page.getByRole("button", { name: /Daisy milk/ }).click();
  await page.getByRole("button", { name: /Record cash sale/ }).click();
  await expect(
    page.getByText("Sale recorded. Your receipt is ready."),
  ).toBeVisible();
  const receipt = await page
    .getByRole("link", { name: "Open customer receipt" })
    .getAttribute("href");
  await field("Counted cash · INR").fill("121");
  await field("Closing note").fill("Till count");
  await click("Close Lane 6");
  await page.getByText(/Lane 6 · closed/).click();
  await expect(
    page.getByText(/Opening .*Sales .*Expected .*121/),
  ).toBeVisible();
  await click("Inventory");
  await page.getByLabel("Category", { exact: true }).fill("Dairy");
  await click("Filter stock");
  const lot = page.getByRole("row").filter({ hasText: "DAIRY-A" });
  await expect(lot).toContainText("5.000");
  await page.goto(receipt!);
  await expect(page.getByText("Please reuse your bag")).toBeVisible();
  expect(errors).toEqual([]);
});

test("dictation requires a local engine and a confirmed product and never issues a sale", async ({
  page,
}) => {
  const headers = { Origin: "http://localhost:3000" };
  const post = async (path: string, data: object) => {
    const r = await page.request.post("/api/v1/" + path, { headers, data });
    expect(r.ok()).toBeTruthy();
    return r.json();
  };
  await post("auth/register", {
    name: "Owner",
    business: "Kitchen Market",
    email: randomUUID() + "@example.test",
    password: randomUUID(),
  });
  const stores = await (await page.request.get("/api/v1/stores")).json();
  for (const sku of ["GREEN", "BLUE"]) {
    const item = await post("products", {
      sku,
      name: sku + " tea",
      price_minor: 500,
      tax_bps: 0,
    });
    await post("inventory/adjust", {
      product_id: item.id,
      store_id: stores[0].id,
      quantity: "5",
      reason: "Opening stock",
    });
  }
  await page.addInitScript(() => {
    let attempts = 0,
      checks = 0;
    class FakeEngine {
      processLocally = false;
      static async available(settings: { processLocally: boolean }) {
        if (settings.processLocally !== true)
          throw Error("Remote recognition forbidden");
        return ++checks === 1 ? "unavailable" : "available";
      }
      onresult!: (v: unknown) => void;
      onerror!: (v: unknown) => void;
      abort() {}
      start() {
        if (!this.processLocally) throw Error("Audio must stay on the device");
        if (++attempts === 1) this.onerror({ error: "not-allowed" });
        else if (attempts === 2)
          this.onresult({
            results: [{ isFinal: true, 0: { transcript: "two tea" } }],
          });
        else
          setTimeout(
            () =>
              this.onresult({
                results: [{ isFinal: true, 0: { transcript: "five green" } }],
              }),
            800,
          );
      }
    }
    Object.defineProperty(window, "SpeechRecognition", { value: FakeEngine });
  });
  const sales: string[] = [];
  page.on("request", (req) => {
    if (req.url().endsWith("/pos/checkout")) sales.push(req.method());
  });
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Checkout" })
    .click();
  await page.getByText("Voice or typed order").click();
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  const mic = btn("Use microphone for one item");
  await mic.click();
  await expect(page.getByText(/speech is unavailable/)).toBeVisible();
  await page.getByLabel("Order text").fill("green");
  await mic.click();
  await expect(page.getByText(/Microphone access denied/)).toBeVisible();
  await expect(page.getByLabel("Order text")).toHaveValue("green");
  await mic.click();
  await expect(page.getByLabel("Draft quantity")).toHaveValue("2");
  const choices = page.getByRole("combobox", {
    name: "Choose product and variant",
  });
  await expect(choices.locator("option")).toHaveCount(3);
  await expect(btn("Add reviewed item")).toBeDisabled();
  await choices.selectOption({ index: 1 });
  await page.getByLabel("Draft quantity").fill("6");
  await expect(btn("Add reviewed item")).toBeDisabled();
  await page.getByLabel("Draft quantity").fill("3");
  await btn("Add reviewed item").click();
  await expect(page.getByLabel(/Quantity for .*tea/)).toHaveValue("3");
  await mic.click();
  await btn("Discard draft").click();
  await page.getByLabel("Order text").fill("blue");
  await expect(
    page.getByRole("button", { name: /Record cash sale/ }),
  ).toBeEnabled();
  expect(sales).toEqual([]);
});
