import AxeBuilder from "@axe-core/playwright";
import { clerk } from "@clerk/testing/playwright";
import { type Browser, expect, type Page, test } from "@playwright/test";

// The same test account as sign-in.spec.ts. Clerk never emails "+clerk_test" addresses.
const TEST_EMAIL = "embr-e2e+clerk_test@example.com";
const API_URL = "http://localhost:8000";

// These tests share one account, so they run one at a time, each starting clean
test.describe.configure({ mode: "serial" });

/** Fails the test if the page breaks any WCAG 2.1 AA accessibility rule */
async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .exclude("nextjs-portal")
    .analyze();
  expect(results.violations).toEqual([]);
}

/** A day as YYYY-MM-DD in local time, like the app; `daysAgo` back from today */
function day(daysAgo = 0): string {
  const date = new Date();
  date.setDate(date.getDate() - daysAgo);
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${String(date.getDate()).padStart(2, "0")}`;
}

/** A day in words, like the app: "Friday, November 20" */
function label(date: string): string {
  const [year, month, dayOfMonth] = date.split("-").map(Number);
  return new Date(year, month - 1, dayOfMonth).toLocaleDateString("en-CA", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

/** A fresh browser (nothing saved in it), signed in as the test account */
async function signedInBrowser(browser: Browser, baseURL: string) {
  const context = await browser.newContext({ baseURL });
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL }]);
  const page = await context.newPage();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await clerk.signIn({ page, emailAddress: TEST_EMAIL });
  await expect(page.getByRole("complementary").getByText("Signed in")).toBeVisible();
  return { context, page };
}

/** Calls our API from the page, as the signed-in person */
async function callApi(page: Page, method: "PUT" | "DELETE", date: string, body?: object) {
  const status = await page.evaluate(
    async ({ api, method, date, body }) => {
      const clerkInPage = (window as unknown as { Clerk: { session: { getToken(): Promise<string> } } })
        .Clerk;
      const token = await clerkInPage.session.getToken();
      const response = await fetch(`${api}/v1/check-ins/${date}`, {
        method,
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: body ? JSON.stringify(body) : undefined,
      });
      return response.status;
    },
    { api: API_URL, method, date, body },
  );
  expect([200, 204]).toContain(status);
}

/** Starts each test with no check-ins today or yesterday in the test account */
async function emptyTheAccount(page: Page) {
  for (const date of [day(0), day(1)]) await callApi(page, "DELETE", date);
}

/** Clicks an answer button by its words (only what's visible: Next.js keeps left pages hidden) */
async function pick(page: Page, answer: string) {
  await page.getByText(answer, { exact: true }).filter({ visible: true }).click();
}

/** Answers every question, with this pain answer, and finishes */
async function checkIn(page: Page, pain: string) {
  const answers = [pain, "A little tight", "Burning bright", "Light", "A good day", "No"];
  for (const answer of answers) {
    await pick(page, answer);
    await page.getByRole("button", { name: "Continue" }).click();
  }
  await page.getByRole("button", { name: "Finish check-in" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("You did something kind for yourself.");
}

test("a signed-in check-in is saved to the account, so a fresh browser sees it", async ({
  browser,
  baseURL,
}) => {
  // Two sign-ins with Clerk over the internet, a check-in and two accessibility
  // scans: on a cold start that runs just past the usual 30 seconds, so give it 3 times as long
  test.slow();
  const first = await signedInBrowser(browser, baseURL!);
  await emptyTheAccount(first.page);

  await first.page.goto("/check-in");
  const saved = first.page.waitForResponse(
    (response) => response.url().endsWith(`/v1/check-ins/${day()}`) && response.request().method() === "PUT",
  );
  await checkIn(first.page, "Loud");
  expect((await saved).status()).toBe(200);
  await first.context.close();

  // A different browser has nothing saved locally: this can only come from the account
  const second = await signedInBrowser(browser, baseURL!);
  await second.page.goto("/check-in");
  await expect(second.page.getByRole("heading", { level: 1 })).toHaveText("Here’s how today felt.");
  await expect(second.page.getByText("Loud", { exact: true })).toBeVisible();
  await expect(second.page.getByText("Your check-ins are saved to your account")).toBeVisible();
  await expectAccessible(second.page);
  await second.context.close();
});

test("a guest's check-in moves into their account when they sign in", async ({ browser, baseURL }) => {
  const setUp = await signedInBrowser(browser, baseURL!);
  await emptyTheAccount(setUp.page);
  await setUp.context.close();

  // As a guest, in a fresh browser
  const context = await browser.newContext({ baseURL });
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  const page = await context.newPage();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/check-in");
  await checkIn(page, "A whisper");

  // Sign in: home asks before moving it, since it might be someone else's
  await page.goto("/");
  await clerk.signIn({ page, emailAddress: TEST_EMAIL });
  const card = page.getByRole("region", { name: /from before you signed in/ });
  await expect(card).toContainText("1 check-in from before you signed in is saved in this browser");
  await expectAccessible(page);
  await card.getByRole("link", { name: "Move it" }).click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Your check-ins are in your account");
  await expect(page.getByText(/Moved 1 check-in from this browser/)).toBeVisible();
  await expectAccessible(page);
  await context.close();

  const fresh = await signedInBrowser(browser, baseURL!);
  await fresh.page.goto("/check-in");
  await expect(fresh.page.getByText("A whisper", { exact: true })).toBeVisible();
  await fresh.context.close();
});

test("when a day is in both the account and the browser, the person chooses which to keep", async ({
  browser,
  baseURL,
}) => {
  // The account already has today: pain "Not there"
  const setUp = await signedInBrowser(browser, baseURL!);
  await emptyTheAccount(setUp.page);
  await callApi(setUp.page, "PUT", day(), {
    questions_version: 1,
    pain: 1,
    stiffness: 2,
    energy: 4,
    mood: 4,
    overall: 4,
    flare: false,
    note: "From my phone",
  });
  await setUp.context.close();

  // This browser has today too, as a guest: pain "Overwhelming"
  const context = await browser.newContext({ baseURL });
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  const page = await context.newPage();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/check-in");
  await checkIn(page, "Overwhelming");

  await page.goto("/");
  await clerk.signIn({ page, emailAddress: TEST_EMAIL });
  await page.getByRole("link", { name: "Move it" }).click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    `You have 2 saved check-ins for ${label(day())}`,
  );
  const fromAccount = page.getByRole("article", { name: "In your account" });
  const fromBrowser = page.getByRole("article", { name: "Saved in this browser" });
  await expect(fromAccount).toContainText("Not there");
  await expect(fromAccount).toContainText("“From my phone”");
  await expect(fromBrowser).toContainText("Overwhelming");
  await expectAccessible(page);

  await fromBrowser.getByRole("button", { name: "Keep this one" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Your check-ins are in your account");
  await context.close();

  const fresh = await signedInBrowser(browser, baseURL!);
  await fresh.page.goto("/check-in");
  await expect(fresh.page.getByText("Overwhelming", { exact: true })).toBeVisible();
  await fresh.context.close();
});

test("a missed day is checked in from the calendar, then deleted and put back with Undo", async ({
  browser,
  baseURL,
}) => {
  const { context, page } = await signedInBrowser(browser, baseURL!);
  await emptyTheAccount(page);
  const yesterday = day(1);

  await page.goto("/calendar");
  // On the 1st of a month, yesterday is in the month before
  if (yesterday.slice(0, 7) !== day().slice(0, 7)) {
    await page.getByRole("button", { name: "Previous month" }).click();
  }
  const square = page.getByRole("button", { name: new RegExp(`^${label(yesterday)}:`) });
  await square.click();
  await expect(page.getByText("Missed this day? You can still check in for any of the last 7 days.")).toBeVisible();
  await page.getByRole("link", { name: `Check in for ${label(yesterday)}` }).click();

  await expect(page.getByText(`Checking in for ${label(yesterday)}`)).toBeVisible();
  await checkIn(page, "Noticeable");
  // Back on the calendar, on yesterday's month even on the 1st of a month
  await page.getByRole("link", { name: "Back to calendar" }).click();
  await expect(page).toHaveURL(new RegExp(`/calendar\\?month=${yesterday.slice(0, 7)}$`));

  // The day is coloured now, from the account
  await expect(square).not.toHaveAccessibleName(/no check-in/);
  await square.click();
  await page.getByRole("button", { name: "Delete this check-in" }).click();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Yes, delete" }).click();

  await expect(page.getByText(`Check-in for ${label(yesterday)} deleted.`)).toBeVisible();
  await expect(square).toHaveAccessibleName(/no check-in/);

  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("Done, it’s back the way it was.")).toBeVisible();
  await expect(square).not.toHaveAccessibleName(/no check-in/);
  await context.close();
});
