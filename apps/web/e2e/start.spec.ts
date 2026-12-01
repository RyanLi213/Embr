import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

/** Fails the test if the page breaks any WCAG 2.1 AA accessibility rule */
async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .exclude("nextjs-portal")
    .analyze();
  expect(results.violations).toEqual([]);
}

/** Text on screen now (Next.js keeps pages you left hidden in the background) */
const shown = (page: Page, text: string) => page.getByText(text).filter({ visible: true });

// The message waits 8 seconds, plus time for the page itself to load
const AFTER_WAITING = { timeout: 20_000 };
const CLERK = /clerk\.accounts\.dev/;

test.beforeEach(async ({ context, page, baseURL }) => {
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  await page.emulateMedia({ reducedMotion: "reduce" });
});

test("says so when sign-in can't start, on every page, and works once it can", async ({ page }) => {
  test.slow(); // it waits for the message, then looks at every page
  await page.route(CLERK, (route) => route.abort());
  await page.goto("/check-in");

  // Grey shapes first
  await expect(page.getByRole("status").filter({ hasText: "Loading your check-ins" })).toBeVisible();
  await expect(shown(page, "Couldn’t start Embr")).toHaveCount(0);

  await expect(shown(page, "Couldn’t start Embr")).toBeVisible(AFTER_WAITING);
  await expect(shown(page, "It may be down, so try again in a few minutes.")).toBeVisible();
  await expectAccessible(page);

  // Every other page says so too, without waiting again
  const menu = page.getByRole("complementary");
  for (const name of ["Home", "Calendar", "Community", "Profile"]) {
    // (Community's link also says it's locked)
    await menu.getByRole("link", { name: new RegExp(`^${name}`) }).click();
    await expect(page).toHaveURL(name === "Home" ? /\/$/ : new RegExp(`/${name.toLowerCase()}$`));
    await expect(shown(page, "Couldn’t start Embr")).toBeVisible();
    await expectAccessible(page);
  }

  // Sign-in is back: trying again opens the page as usual
  await page.unroute(CLERK);
  await menu.getByRole("link", { name: "Check in", exact: true }).click();
  await expect(page).toHaveURL(/\/check-in$/); // not the last page's Try again
  await page.getByRole("button", { name: "Try again" }).filter({ visible: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("How is your pain today?", AFTER_WAITING);
});

test("says when it's the browser blocking storage", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      get() {
        throw new DOMException("blocked", "SecurityError");
      },
    });
  });
  await page.goto("/check-in");

  await expect(shown(page, "This browser is blocking storage")).toBeVisible(AFTER_WAITING);
  await expect(shown(page, "open Embr in another browser")).toBeVisible();
  await expect(shown(page, "Couldn’t start Embr")).toHaveCount(0);
  await expectAccessible(page);
});

test("opens as usual when sign-in starts late", async ({ page }) => {
  test.slow();
  // Clerk's code takes longer to arrive than the message waits
  await page.route(CLERK, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 11_000));
    await route.continue();
  });
  await page.goto("/check-in");
  await expect(shown(page, "Couldn’t start Embr")).toBeVisible(AFTER_WAITING);

  await page.unroute(CLERK);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("How is your pain today?", {
    timeout: 60_000,
  });
  await expect(shown(page, "Couldn’t start Embr")).toHaveCount(0);
});
