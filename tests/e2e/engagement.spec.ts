import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

test("owner reviews a campaign and a linked customer can withdraw and unlink", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const login = {
    email: randomUUID() + "@example.test",
    password: randomUUID(),
  };
  const register = await page.request.post("/api/v1/auth/register", {
    headers: { Origin: "http://localhost:3000" },
    data: {
      name: "Owner",
      business: "Kitchen Market",
      ...login,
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
  await page.getByText("Prepare a wallet offer").click();
  await page.getByLabel("Sponsor name").fill("Example Farm");
  await page
    .getByLabel("Offer and eligibility terms")
    .fill("Show this offer before buying tea.");
  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  await page.getByLabel("Offer valid through").fill(tomorrow);
  await button("Save sponsored draft").click();
  await page.getByLabel("I checked the sponsor").check();
  await button("Approve sponsored offer").click();
  await expect(
    page.getByText("Sponsored · Example Farm · active"),
  ).toBeVisible();
  await page.getByLabel("Campaign title").fill("Tea club");
  await page
    .getByLabel("Message", { exact: true })
    .fill("An invitation to tea");
  await button("Save campaign").click();
  await page.getByText("Review for local scheduling").click();
  await button("Freeze audience").click();
  await expect(page.getByText(/1 eligible ·/)).toBeVisible();
  // A live worker may finish an immediate delivery before the next click.
  const future = await page.evaluate(() => {
    const d = new Date(Date.now() + 30 * 60_000);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60_000)
      .toISOString()
      .slice(0, 16);
  });
  await page.getByLabel("Optional new start time").fill(future);
  await button("Schedule campaign").click();
  await button("Pause campaign").click();
  await expect(button("Resume campaign")).toBeVisible();
  // Make the visible Resume action stale using an independent signed-in request.
  const loginResponse = await request.post("/api/v1/auth/login", {
    headers: { Origin: "http://localhost:3000" },
    data: login,
  });
  expect(loginResponse.ok()).toBeTruthy();
  const calendar = await request.get("/api/v1/engagement/calendar");
  const [campaign] = (await calendar.json()).campaigns;
  const resumed = await request.post(
    "/api/v1/engagement/campaigns/" + campaign.id + "/action",
    {
      headers: { Origin: "http://localhost:3000" },
      data: { action: "resume" },
    },
  );
  expect(resumed.status()).toBe(200);
  await button("Resume campaign").click();
  await expect(
    page.getByText(/The campaign changed before this action/),
  ).toBeVisible();
  await expect(button("Pause campaign")).toBeVisible();
  await expect(button("Resume campaign")).toHaveCount(0);
  await button("Pause campaign").click();
  await expect(button("Resume campaign")).toBeVisible();
  await button("My wallet").click();
  await page.getByLabel("One-time code from the merchant").fill(code);
  await button("Link rewards").click();
  await page.getByText("Optional sponsored offers").click();
  await expect(button("Show today's sponsored offer")).toHaveCount(0);
  await button("Allow sponsored offers").click();
  await button("Show today's sponsored offer").click();
  const slot = page.getByRole("complementary", { name: "Sponsored offer" });
  await expect(slot).toContainText("Sponsored · Example Farm");
  await button("Withdraw sponsored offers").click();
  await expect(slot).toHaveCount(0);
  await expect(button("Allow sponsored offers")).toBeVisible();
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
