import { test, expect } from "playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/examples/demo/");
  await expect(page.getByRole("status")).toHaveText("Resolver ready.");
});

test("one named help context for successive topics; application form state survives", async ({ page, context }) => {
  await page.locator("#host").fill("changed-host");
  const popupPromise = page.waitForEvent("popup");
  await page.getByRole("link", { name: "Open Help" }).click();
  const help = await popupPromise;
  await expect(help).toHaveURL(/\/help\/network\.html$/);
  await expect(help.locator("h1")).toBeVisible();

  await page.getByRole("link", { name: "Host name help" }).click();
  await expect(help).toHaveURL(/topic=hostname#hostname$/);
  await expect(page.locator("#host")).toHaveValue("changed-host");
  await expect(page).toHaveURL(/\/examples\/demo\/$/);
  expect(context.pages()).toHaveLength(2);

  await page.getByRole("button", { name: "Add a help link" }).click();
  await page.getByRole("link", { name: "DNS documentation" }).click();
  await expect(help).toHaveURL(/topic=dns#dns$/);
  expect(context.pages()).toHaveLength(2);
});

test("visible Help link supports keyboard activation", async ({ page }) => {
  const link = page.getByRole("link", { name: "Address help" });
  await link.focus();
  const popupPromise = page.waitForEvent("popup");
  await page.keyboard.press("Enter");
  const help = await popupPromise;
  await expect(help).toHaveURL(/topic=address#address$/);
});

test("simulated blocked popup leaves the fallback link un-canceled", async ({ page }) => {
  // Observe the event after the document-level resolver; prevent navigation
  // in the harness only, so the application's status can be inspected.
  await page.evaluate(() => {
    window.open = () => null;
    window.addEventListener("click", event => {
      window.__fallbackWasAvailable = !event.defaultPrevented;
      event.preventDefault();
    }, { once: true });
  });
  await page.getByRole("link", { name: "Open Help" }).click();
  await expect(page.getByRole("status")).toContainText("Popup blocked or unavailable");
  expect(await page.evaluate(() => window.__fallbackWasAvailable)).toBe(true);
});

test("field-sensitive keyboard event maps to the expected topic", async ({ page }) => {
  // Synthetic dispatch tests mapping without relying on OS interception of F1.
  await page.evaluate(() => {
    window.open = (url, name) => {
      window.__helpRequest = { url, name };
      return { focus() {} };
    };
  });
  await page.locator("#secondary").focus();
  await page.locator("#secondary").dispatchEvent("keydown", { key: "F1", bubbles: true, cancelable: true });
  const request = await page.evaluate(() => window.__helpRequest);
  expect(request.name).toBe("context-help");
  expect(request.url).toMatch(/topic=address#address$/);
});
