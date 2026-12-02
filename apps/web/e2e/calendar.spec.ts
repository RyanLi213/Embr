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

// Made-up check-ins saved in the browser before the page opens
const day = (date: string, answers: Record<string, unknown> = {}) => ({
  date,
  pain: 2,
  stiffness: 2,
  energy: 4,
  mood: 4,
  overall: 4,
  flare: false,
  note: "",
  ...answers,
});
const CHECK_INS = {
  "2026-11-09": day("2026-11-09", { flare: true }),
  "2026-11-20": day("2026-11-20", {
    pain: 4,
    stiffness: 3,
    energy: 2,
    mood: 2,
    overall: 2,
    note: "Felt better after a warm shower",
  }),
  "2026-11-21": day("2026-11-21"),
  // Months back, for the month picker
  "2026-03-02": day("2026-03-02"),
  "2026-03-14": day("2026-03-14"),
};

/** The month's name above the calendar, which opens the month picker */
const monthName = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

test.beforeEach(async ({ context, page, baseURL }) => {
  await context.addCookies([{ name: "embr-welcomed", value: "yes", url: baseURL! }]);
  await page.emulateMedia({ reducedMotion: "reduce" });
  // Freeze the browser's clock at 7 pm on Sunday, November 22, 2026
  await page.clock.setFixedTime(new Date(2026, 10, 22, 19));
  await page.addInitScript((saved) => {
    localStorage.setItem("embr-check-ins", saved);
  }, JSON.stringify(CHECK_INS));
});

test("a guest looks back over their days", async ({ page }) => {
  await page.goto("/calendar");
  await expect(page.getByRole("heading", { level: 1, name: "Calendar" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "November 2026" })).toBeVisible();

  // Today isn't checked in yet, and the earlier days have their colours
  await expect(page.getByRole("heading", { name: "No check-in yet" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Monday, November 9: flare day" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Saturday, November 21: good day" })).toBeVisible();
  await expectAccessible(page);

  // Tapping a day shows its answers and note
  await page.getByRole("button", { name: "Friday, November 20: hard day" }).click();
  await expect(page.getByRole("heading", { name: "A harder day" })).toBeVisible();
  await expect(page.getByText("“Felt better after a warm shower”")).toBeVisible();
  await expectAccessible(page);

  // Back a month, and forward again
  await page.getByRole("button", { name: "Previous month" }).click();
  await expect(page.getByRole("heading", { name: "October 2026" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Pick a day" })).toBeVisible();
  await page.getByRole("button", { name: "Next month" }).click();
  await expect(page.getByRole("button", { name: "Next month" })).toBeDisabled();

  // Today's empty day leads to the check-in
  await page.getByRole("button", { name: /^Sunday, November 22: today/ }).click();
  await page.getByRole("link", { name: "Check in now" }).click();
  await expect(page).toHaveURL(/\/check-in$/);
});

test("on a phone, tapping a day brings its details into view", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/calendar");

  const details = page.getByRole("heading", { name: "A harder day" });
  await page.getByRole("button", { name: "Friday, November 20: hard day" }).click();
  await expect(details).toBeInViewport();
});

test("a missed day's check-in button fits inside its card, even on the narrowest one", async ({ page }) => {
  // At this width the card beside the calendar is at its narrowest
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/calendar");

  await page.getByRole("button", { name: /^Wednesday, November 18:/ }).click();
  const card = page.getByRole("region", { name: "No check-in" });
  const button = card.getByRole("link", { name: "Check in for this day" });
  await expect(button).toHaveAttribute("href", "/check-in?date=2026-11-18");

  const outside = (await card.boundingBox())!;
  const inside = (await button.boundingBox())!;
  expect(inside.x).toBeGreaterThanOrEqual(outside.x);
  expect(inside.x + inside.width).toBeLessThanOrEqual(outside.x + outside.width);
  // On one line, with the words fitting inside. Fonts differ between systems,
  // so it checks the words fit rather than an exact width.
  expect(inside.height).toBe(56);
  expect(await button.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
});

test("a guest jumps months back with the month picker, and comes back to that month", async ({ page }) => {
  await page.goto("/calendar");

  // The picker shows the year, with how many days were checked in each month
  await monthName(page, "November 2026").click();
  const picker = page.getByRole("dialog", { name: "Choose a month" });
  await expect(picker).toBeVisible();
  await expect(picker.getByRole("button", { name: "Nov (November), 3 check-ins, 2026" })).toBeVisible();
  await expect(picker.getByRole("button", { name: "Dec (December) 2026" })).toBeDisabled();
  await expectAccessible(page);

  await picker.getByRole("button", { name: "Mar (March), 2 check-ins, 2026" }).click();
  await expect(picker).toBeHidden();
  await expect(page.getByRole("heading", { name: "March 2026" })).toBeVisible();
  await expect(page).toHaveURL(/\/calendar\?month=2026-03$/);

  // Reloading keeps the month
  await page.reload();
  await expect(page.getByRole("button", { name: "Saturday, March 14: good day" })).toBeVisible();

  // Opening a day's check-in, then the browser's Back button, lands on March again
  await page.getByRole("button", { name: "Saturday, March 14: good day" }).click();
  await page.getByRole("link", { name: "Change answers" }).click();
  await expect(page).toHaveURL(/\/check-in\?date=2026-03-14&change=1$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/calendar\?month=2026-03$/);
  await expect(page.getByRole("heading", { name: "March 2026" })).toBeVisible();

  // ...and so does the check-in page's own Back link
  await page.goto("/check-in?date=2026-03-14");
  await page.getByRole("link", { name: "Back", exact: true }).click();
  await expect(page).toHaveURL(/\/calendar\?month=2026-03$/);
  await expect(page.getByRole("heading", { name: "March 2026" })).toBeVisible();

  // Back to this month in one tap
  await monthName(page, "March 2026").click();
  await page.getByRole("dialog", { name: "Choose a month" }).getByRole("button", { name: "This month" }).click();
  await expect(page.getByRole("heading", { name: "November 2026" })).toBeVisible();
  await expect(page).toHaveURL(/\/calendar$/);
});

test("on a phone, the month picker fits on the screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/calendar");

  await monthName(page, "November 2026").click();

  await expect(page.getByRole("dialog", { name: "Choose a month" })).toBeInViewport({ ratio: 1 });
});

test("a day's Delete button sits beside Change answers on a computer, and under it on a phone", async ({
  page,
}) => {
  await page.goto("/check-in?date=2026-11-20");
  const change = page.getByRole("button", { name: "Change answers" });
  const remove = page.getByRole("button", { name: "Delete this check-in" });
  const top = async (element: ReturnType<Page["getByRole"]>) => (await element.boundingBox())!.y;

  await expect(remove).toBeVisible();
  expect(await top(remove)).toBe(await top(change));
  // The same width, side by side, with every word fitting inside (fonts differ between systems)
  expect((await remove.boundingBox())!.width).toBe((await change.boundingBox())!.width);
  for (const button of [change, remove]) {
    expect(await button.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  }

  // Asking "Delete...?" takes the button's place in the row
  await remove.click();
  const asking = page.getByRole("group", { name: "Delete your check-in for Friday, November 20?" });
  await expect(asking).toBeVisible();
  expect(await top(asking)).toBe(await top(change));
  await expectAccessible(page);
  await page.getByRole("button", { name: "Cancel" }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(remove).toBeVisible();
  expect(await top(remove)).toBeGreaterThan(await top(change));
});
