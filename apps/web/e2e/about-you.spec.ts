import AxeBuilder from "@axe-core/playwright";
import { clerk } from "@clerk/testing/playwright";
import { expect, type Page, test } from "@playwright/test";

// The same test account as the other signed-in tests. Clerk never emails "+clerk_test" addresses.
const TEST_EMAIL = "embr-e2e+clerk_test@example.com";
const API_URL = "http://localhost:8000";
const TITLE = "What Ask Embr knows about you";

// Uses the same account as the check-in tests at the same time, which is fine: this
// test only touches the account's "about you" answers, and nothing else does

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
