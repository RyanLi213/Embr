import AxeBuilder from "@axe-core/playwright";
import { clerk } from "@clerk/testing/playwright";
import { expect, type Page, test } from "@playwright/test";

// The same test account as the other signed-in tests. Clerk never emails "+clerk_test" addresses.
const TEST_EMAIL = "embr-e2e+clerk_test@example.com";
const API_URL = "http://localhost:8000";
const TITLE = "What Ask Embr knows about you";

// Uses the same account as the check-in tests at the same time, which is fine: these
// tests only touch the account's "about you" answers and Ask Embr. Both tests that change
// the answers live in this one file, so they run one after the other, never together.
//
// Ask Embr runs on the fake AI (playwright.config.ts): it finds the test page saved in
// global setup and answers with its first sentence, so nothing here costs money.

/** Fails the test if the page breaks any WCAG 2.1 AA accessibility rule */
async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .exclude("nextjs-portal")
    .analyze();
  expect(results.violations).toEqual([]);
}

/** Deletes the test account's answers through the API, so the test starts clean */
async function deleteAnswers(page: Page) {
  const status = await page.evaluate(async (api) => {
    const clerkInPage = (window as unknown as { Clerk: { session: { getToken(): Promise<string> } } }).Clerk;
    const token = await clerkInPage.session.getToken();
    const response = await fetch(`${api}/v1/me/about-you`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    return response.status;
  }, API_URL);
  expect(status).toBe(204);
}

test("a signed-in person adds, changes and deletes what Ask Embr knows about them", async ({
  browser,
  baseURL,
}) => {
  const context = await browser.newContext({ baseURL });
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  const page = await context.newPage();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await clerk.signIn({ page, emailAddress: TEST_EMAIL });
  await expect(page.getByRole("complementary").getByText("Signed in")).toBeVisible();
  await deleteAnswers(page);

  // Nothing saved yet
  await page.goto("/profile");
  const card = page.getByRole("region", { name: TITLE });
  await expect(card.getByText(/^Nothing saved yet\./)).toBeVisible();
  await expectAccessible(page);

  // Adding
  await card.getByRole("button", { name: "Add" }).click();
  for (const answer of ["Osteoarthritis (OA)", "Knees", "Exercise and movement"]) {
    await card.getByText(answer, { exact: true }).click();
  }
  await expectAccessible(page);
  await card.getByRole("button", { name: "Save" }).click();

  // Saved, and still there after a reload (so it's in the account, not just on screen)
  await expect(card.getByText("Saved.")).toBeVisible();
  await page.reload();
  await expect(card.getByText("Osteoarthritis (OA)")).toBeVisible();
  await expect(card.getByText("Knees", { exact: true })).toBeVisible();
  await expect(card.getByText("Exercise and movement")).toBeVisible();
  await expectAccessible(page);

  // Changing starts with the saved picks
  await card.getByRole("button", { name: "Change" }).click();
  await expect(card.getByLabel("Knees")).toBeChecked();
  await card.getByText("Hips", { exact: true }).click();
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByText("Knees, Hips")).toBeVisible();

  // Deleting asks first
  await card.getByRole("button", { name: "Delete" }).click();
  await expect(card.getByText("Delete what Ask Embr knows about you?")).toBeVisible();
  await expect(card.getByRole("button", { name: "Cancel" })).toBeFocused();
  await expectAccessible(page);
  await card.getByRole("button", { name: "Delete" }).click();

  await expect(card.getByText("Deleted.")).toBeVisible();
  await page.reload();
  await expect(card.getByText(/^Nothing saved yet\./)).toBeVisible();
  await context.close();
});

test("a signed-in person answers the first questions, then asks Ask Embr", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL });
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  const page = await context.newPage();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await clerk.signIn({ page, emailAddress: TEST_EMAIL });
  await expect(page.getByRole("complementary").getByText("Signed in")).toBeVisible();
  await deleteAnswers(page);

  // The first visit: three quick questions, then save
  await page.getByRole("complementary").getByRole("link", { name: "Ask Embr" }).click();
  await expect(page.getByText("Which kind of arthritis do you have?")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Osteoarthritis (OA)" }).click();
  await page.getByRole("button", { name: "Done" }).click();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("Here’s what I’ll remember: Osteoarthritis (OA).")).toBeVisible();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(/Ask me anything about living with OA\.$/)).toBeVisible();

  // Saving the answers loads the news picked for them: fake mode's test item is for OA
  const news = page.getByRole("region", { name: "New for you" });
  await expect(news.getByRole("link", { name: "A new jar opener (test news) (opens in a new tab)" })).toHaveAttribute(
    "href",
    "https://example.org/embr-test-news",
  );
  await expect(news.getByText("Summaries written by AI from outside articles.")).toBeVisible();
  await expectAccessible(page);

  // A question the test page answers. It shares words with the page, so the fake search finds it
  const conversation = page.getByRole("list", { name: "Conversation" });
  await page.getByRole("textbox", { name: "Your question" }).fill("What helps stiff hands?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(
    conversation.getByText(
      "From the guides: Warm water, gentle hand exercises and a jar opener can make stiff hands easier in the morning.",
    ),
  ).toBeVisible();
  await expect(
    conversation.getByRole("link", { name: "Living with arthritis (test page) · Embr test page (opens in a new tab)" }),
  ).toHaveAttribute("href", "https://example.org/embr-test-guide");

  // It heard "hands", which isn't saved yet, and offers to remember it
  await expect(conversation.getByText("Want me to remember this? Add: Hands and wrists.")).toBeVisible();
  await conversation.getByRole("button", { name: "Update" }).click();
  await expect(
    conversation.getByText("Saved. You can change or delete this on your Profile page any time."),
  ).toBeVisible();
  await expectAccessible(page);

  // A medication decision gets the fixed reply, never an answer
  await page.getByRole("textbox", { name: "Your question" }).fill("Should I stop taking my pills?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(
    conversation.getByText(
      "I can’t help with medication, diagnosis or treatment decisions. Your doctor or pharmacist knows your situation and can help with that. I’m happy to share general information about living with arthritis.",
    ),
  ).toBeVisible();
  await expectAccessible(page);

  // New chat clears it, back to the hello
  await page.getByRole("button", { name: "New chat" }).click();
  await expect(conversation).toHaveCount(0);
  await expect(page.getByRole("button", { name: "What helps with stiff hands in the morning?" })).toBeVisible();

  // The update was saved to the account
  await page.goto("/profile");
  await expect(page.getByRole("region", { name: TITLE }).getByText("Hands and wrists")).toBeVisible();

  await deleteAnswers(page);
  await context.close();
});

test("a guest on a phone finds Ask Embr locked, and every menu label fits", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, viewport: { width: 390, height: 844 } });
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  const page = await context.newPage();
  await page.goto("/");

  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: "Ask Embr" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Questions about living with arthritis?");
  await expect(page.getByRole("link", { name: /Sign in to unlock/ })).toBeVisible();

  // Six items share the bar: each label sits on one line and isn't cut off
  const links = menu.getByRole("link");
  await expect(links).toHaveCount(6);
  for (const link of await links.all()) {
    const fits = await link.evaluate((element) => {
      const text = [...element.childNodes].find((node) => node.nodeType === Node.TEXT_NODE)!;
      const range = document.createRange();
      range.selectNodeContents(text);
      return range.getClientRects().length === 1 && element.scrollWidth <= element.clientWidth;
    });
    expect(fits, (await link.getAttribute("href")) ?? "a menu link").toBe(true);
  }
  await context.close();
});
