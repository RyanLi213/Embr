import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { loadCheckIns, saveCheckIn } from "@/lib/store-load-check-in";
import { signInAs } from "@/test/clerk";
import { currentAddress, visit } from "@/test/navigation";
import { renderInApp, renderOnServer } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import { CalendarView } from "./calendar-view";

// The calendar reads its month from the address
vi.mock("next/navigation", () => import("@/test/navigation"));

// Made-up answers: a good day unless a test changes some of them
const checkIn = (date: string, answers: Partial<CheckIn> = {}): CheckIn => ({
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

const HARD = { pain: 4, stiffness: 3, energy: 2, mood: 2, overall: 2 };

/** A day's button, found by the start of what a screen reader says */
const day = (label: string) => screen.getByRole("button", { name: new RegExp(`^${label}:`) });
const details = () => screen.getByRole("region", { name: /day|check-in/i });
const dayHeading = () => screen.getByRole("heading", { level: 2, name: /day|check-in/i });
const monthHeading = (name: string) => screen.findByRole("heading", { level: 2, name });

/** Opens the month picker from the month's name, and taps a month in it */
function pickMonth(showing: string, picked: RegExp | string) {
  fireEvent.click(screen.getByRole("button", { name: showing }));
  fireEvent.click(within(screen.getByRole("dialog", { name: "Choose a month" })).getByRole("button", { name: picked }));
}

describe("CalendarView", () => {
  beforeEach(() => {
    localStorage.clear();
    visit("/calendar");
    // Only the clock is faked, so everything else runs as normal
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 10, 22, 19)); // 7 pm on Sunday, November 22
    // The test browser can't scroll, so stand in for it
    Element.prototype.scrollIntoView = vi.fn();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("opens on this month, showing today", () => {
    renderInApp(<CalendarView />);

    expect(screen.getByRole("heading", { name: "November 2026" })).toBeInTheDocument();
    expect(day("Sunday, November 22")).toHaveAccessibleName(
      "Sunday, November 22: today, not checked in yet",
    );
    expect(day("Sunday, November 22")).toHaveAttribute("aria-pressed", "true");
    expect(dayHeading()).toHaveTextContent("No check-in yet");
    expect(screen.getByRole("link", { name: "Check in now" })).toHaveAttribute("href", "/check-in");
  });

  it("tells each day's colour from its check-in", () => {
    saveCheckIn(checkIn("2026-11-21"));
    saveCheckIn(checkIn("2026-11-20", HARD));
    saveCheckIn(checkIn("2026-11-09", { flare: true }));
    renderInApp(<CalendarView />);

    expect(day("Saturday, November 21")).toHaveAccessibleName("Saturday, November 21: good day");
    expect(day("Friday, November 20")).toHaveAccessibleName("Friday, November 20: hard day");
    expect(day("Monday, November 9")).toHaveAccessibleName("Monday, November 9: flare day");
    expect(day("Thursday, November 19")).toHaveAccessibleName("Thursday, November 19: no check-in");
  });

  it.each([
    { name: "good", answers: {}, heading: "A good day" },
    { name: "okay", answers: { pain: 3, stiffness: 3, energy: 3, mood: 3, overall: 3 }, heading: "An okay day" },
    { name: "hard", answers: HARD, heading: "A harder day" },
    { name: "flare", answers: { flare: true }, heading: "A flare day" },
  ])("names a $name day", ({ answers, heading }) => {
    saveCheckIn(checkIn("2026-11-20", answers));
    renderInApp(<CalendarView />);

    fireEvent.click(day("Friday, November 20"));
    expect(dayHeading()).toHaveTextContent(heading);
  });

  it("shows a past day's answers and note when it is tapped", () => {
    saveCheckIn(checkIn("2026-11-20", { ...HARD, note: "Felt better after a warm shower" }));
    renderInApp(<CalendarView />);

    fireEvent.click(day("Friday, November 20"));

    expect(day("Friday, November 20")).toHaveAttribute("aria-pressed", "true");
    expect(day("Sunday, November 22")).toHaveAttribute("aria-pressed", "false");
    const panel = details();
    expect(panel).toHaveTextContent("Friday, November 20");
    expect(panel).toHaveTextContent("Pain was loud and your mood felt a bit grey.");
    expect(within(panel).getByText("Pain").nextSibling).toHaveTextContent("Loud");
    expect(within(panel).getByText("Overall").nextSibling).toHaveTextContent("Rough edges");
    expect(panel).toHaveTextContent("Note: “Felt better after a warm shower”");
    // Any day's answers can be changed, opening the check-in for that day
    expect(within(panel).getByRole("link", { name: /Change answers/ })).toHaveAttribute(
      "href",
      "/check-in?date=2026-11-20&change=1",
    );
    expect(within(panel).getByRole("button", { name: /Delete this check-in/ })).toBeInTheDocument();
  });

  it("scrolls the details into view after a tap, for phones", () => {
    renderInApp(<CalendarView />);

    fireEvent.click(day("Thursday, November 19"));
    expect(Element.prototype.scrollIntoView).toHaveBeenCalledWith({ block: "nearest" });
  });

  it("lets today's check-in be changed once it is done", () => {
    saveCheckIn(checkIn("2026-11-22"));
    renderInApp(<CalendarView />);

    expect(dayHeading()).toHaveTextContent("A good day");
    expect(screen.getByRole("link", { name: /Change answers/ })).toHaveAttribute(
      "href",
      "/check-in?date=2026-11-22&change=1",
    );
  });

  it("offers a check-in for a day missed in the last 7 days, and says why", () => {
    renderInApp(<CalendarView />);

    fireEvent.click(day("Sunday, November 15")); // 7 days ago: the last one allowed

    expect(dayHeading()).toHaveTextContent("No check-in");
    expect(details()).toHaveTextContent(
      "Missed this day? You can still check in for any of the last 7 days.",
    );
    expect(screen.getByRole("link", { name: /Check in for Sunday, November 15/ })).toHaveAttribute(
      "href",
      "/check-in?date=2026-11-15",
    );
  });

  it("says a day with no check-in is too long ago after 7 days", () => {
    renderInApp(<CalendarView />);

    fireEvent.click(day("Saturday, November 14")); // 8 days ago

    expect(details()).toHaveTextContent(
      "There isn’t a check-in for this day. You can only check in for the last 7 days.",
    );
    expect(within(details()).queryByRole("link")).not.toBeInTheDocument();
  });

  it("deletes a day's check-in after asking, and can undo it", async () => {
    saveCheckIn(checkIn("2026-11-20", HARD));
    renderInApp(<CalendarView />);
    fireEvent.click(day("Friday, November 20"));

    fireEvent.click(screen.getByRole("button", { name: /Delete this check-in/ }));
    expect(screen.getByRole("group", { name: "Delete your check-in for Friday, November 20?" })).toBeInTheDocument();
    // Focus goes to the safe answer
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));

    await waitFor(() => expect(loadCheckIns()["2026-11-20"]).toBeUndefined());
    expect(day("Friday, November 20")).toHaveAccessibleName("Friday, November 20: no check-in");
    expect(screen.getByRole("status")).toHaveTextContent("Check-in for Friday, November 20 deleted.");

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(loadCheckIns()["2026-11-20"]).toEqual(checkIn("2026-11-20", HARD)));
    expect(day("Friday, November 20")).toHaveAccessibleName("Friday, November 20: hard day");
  });

  it("keeps the check-in when deleting is cancelled", () => {
    saveCheckIn(checkIn("2026-11-20"));
    renderInApp(<CalendarView />);
    fireEvent.click(day("Friday, November 20"));

    fireEvent.click(screen.getByRole("button", { name: /Delete this check-in/ }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(loadCheckIns()["2026-11-20"]).toBeDefined();
    expect(screen.getByRole("button", { name: /Delete this check-in/ })).toBeInTheDocument();
  });

  it("doesn't let future days be picked", () => {
    renderInApp(<CalendarView />);

    expect(day("Monday, November 23")).toBeDisabled();
    expect(day("Monday, November 23")).toHaveAccessibleName("Monday, November 23: still to come");
  });

  it("goes back a month and forward again, but not past this month", () => {
    saveCheckIn(checkIn("2026-10-15"));
    renderInApp(<CalendarView />);
    const next = screen.getByRole("button", { name: "Next month" });
    expect(next).toBeDisabled();

    fireEvent.click(day("Friday, November 20"));
    fireEvent.click(screen.getByRole("button", { name: "Previous month" }));
    expect(screen.getByRole("heading", { name: "October 2026" })).toBeInTheDocument();
    expect(day("Thursday, October 15")).toHaveAccessibleName("Thursday, October 15: good day");
    // The day picked in November doesn't stay picked
    expect(screen.getByRole("heading", { level: 2, name: "Pick a day" })).toBeInTheDocument();
    expect(next).toBeEnabled();

    fireEvent.click(next);
    expect(screen.getByRole("heading", { name: "November 2026" })).toBeInTheDocument();
    expect(day("Sunday, November 22")).toHaveAttribute("aria-pressed", "true");
  });

  it("keeps the month in the address, without adding steps to the browser's history", () => {
    renderInApp(<CalendarView />);
    const steps = window.history.length;

    fireEvent.click(screen.getByRole("button", { name: "Previous month" }));
    expect(currentAddress()).toBe("/calendar?month=2026-10");

    fireEvent.click(screen.getByRole("button", { name: "Next month" }));
    // This month is plain /calendar
    expect(currentAddress()).toBe("/calendar");
    expect(window.history.length).toBe(steps);
  });

  it("opens on the month in the address, for example coming back from a check-in", () => {
    saveCheckIn(checkIn("2026-03-14"));
    visit("/calendar?month=2026-03");
    renderInApp(<CalendarView />);

    expect(screen.getByRole("heading", { name: "March 2026" })).toBeInTheDocument();
    expect(day("Saturday, March 14")).toHaveAccessibleName("Saturday, March 14: good day");
    expect(screen.getByRole("button", { name: "Next month" })).toBeEnabled();
    expect(screen.getByRole("heading", { level: 2, name: "Pick a day" })).toBeInTheDocument();
  });

  it.each(["2027-05", "2026-13", "hello"])("shows this month for ?month=%s, and tidies the address", async (month) => {
    visit(`/calendar?month=${month}`);
    renderInApp(<CalendarView />);

    expect(screen.getByRole("heading", { name: "November 2026" })).toBeInTheDocument();
    await waitFor(() => expect(currentAddress()).toBe("/calendar"));
  });

  it("jumps to a month picked from the month picker", async () => {
    saveCheckIn(checkIn("2026-03-14", HARD));
    renderInApp(<CalendarView />);
    fireEvent.click(day("Friday, November 20"));

    pickMonth("November 2026", "Mar (March), 1 check-in, 2026");

    expect(await monthHeading("March 2026")).toBeInTheDocument();
    expect(day("Saturday, March 14")).toHaveAccessibleName("Saturday, March 14: hard day");
    expect(currentAddress()).toBe("/calendar?month=2026-03");
    // The day picked in November doesn't stay picked
    expect(screen.getByRole("heading", { level: 2, name: "Pick a day" })).toBeInTheDocument();
  });

  it("goes back to this month from the month picker", async () => {
    visit("/calendar?month=2025-06");
    renderInApp(<CalendarView />);

    pickMonth("June 2025", "This month");

    expect(await monthHeading("November 2026")).toBeInTheDocument();
    expect(currentAddress()).toBe("/calendar");
    expect(day("Sunday, November 22")).toHaveAttribute("aria-pressed", "true");
  });

  describe("when the clock passes midnight into a new month", () => {
    beforeEach(() => {
      // The page looks at the clock once a minute, so that timer is faked too
      vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
      vi.setSystemTime(new Date(2026, 11, 31, 23, 58)); // December 31
    });

    function passMidnight() {
      act(() => {
        vi.setSystemTime(new Date(2027, 0, 1, 0, 1));
        vi.advanceTimersByTime(60_000);
      });
    }

    it("moves to the new month and year, where the old one is still a step back", () => {
      saveCheckIn(checkIn("2026-12-31"));
      renderInApp(<CalendarView />);
      expect(screen.getByRole("heading", { name: "December 2026" })).toBeInTheDocument();

      passMidnight();

      expect(screen.getByRole("heading", { name: "January 2027" })).toBeInTheDocument();
      expect(day("Friday, January 1")).toHaveAttribute("aria-pressed", "true");
      fireEvent.click(screen.getByRole("button", { name: "Previous month" }));
      expect(screen.getByRole("heading", { name: "December 2026" })).toBeInTheDocument();
      expect(day("Thursday, December 31")).toHaveAccessibleName("Thursday, December 31: good day");
    });

    it("stays on a month that was asked for in the address", () => {
      visit("/calendar?month=2026-12");
      renderInApp(<CalendarView />);

      passMidnight();

      expect(screen.getByRole("heading", { name: "December 2026" })).toBeInTheDocument();
      expect(currentAddress()).toBe("/calendar?month=2026-12");
    });

    it("shows today in the new month, instead of a day tapped in the old one", async () => {
      signInAs();
      server.use(
        http.get(`${API_URL}/v1/check-ins`, ({ request }) => {
          const from = new URL(request.url).searchParams.get("from");
          return HttpResponse.json(from === "2026-12-01" ? [apiCheckIn(checkIn("2026-12-28"))] : []);
        }),
      );
      renderInApp(<CalendarView />);
      fireEvent.click(await screen.findByRole("button", { name: "Monday, December 28: good day" }));
      expect(dayHeading()).toHaveTextContent("A good day");

      passMidnight();
      await screen.findByRole("button", { name: /^Friday, January 1:/ });

      // December 28 was checked in, but January's days can't say so
      expect(screen.queryByText(/Missed this day/)).not.toBeInTheDocument();
      expect(details()).toHaveTextContent("Friday, January 1");
      expect(screen.getByRole("link", { name: "Check in now" })).toBeInTheDocument();
    });
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());

    it("shows the account's check-ins, asking for the month on screen", async () => {
      // The browser's own check-ins don't count once signed in
      saveCheckIn(checkIn("2026-11-21"));
      const asked: string[] = [];
      server.use(
        http.get(`${API_URL}/v1/check-ins`, ({ request }) => {
          const url = new URL(request.url);
          asked.push(`${url.searchParams.get("from")} to ${url.searchParams.get("to")}`);
          return HttpResponse.json(
            url.searchParams.get("from") === "2026-11-01" ? [apiCheckIn(checkIn("2026-11-20", HARD))] : [],
          );
        }),
      );
      renderInApp(<CalendarView />);

      expect(
        await screen.findByRole("button", { name: "Friday, November 20: hard day" }),
      ).toBeInTheDocument();
      expect(day("Saturday, November 21")).toHaveAccessibleName("Saturday, November 21: no check-in");
      // November is shown, and October is loaded ahead, so going back is instant
      await waitFor(() => expect(asked).toEqual(["2026-11-01 to 2026-11-30", "2026-10-01 to 2026-10-31"]));
    });

    it("says so, and tries again, when the account's check-ins couldn't load", async () => {
      let fail = true;
      server.use(
        http.get(`${API_URL}/v1/check-ins`, () =>
          fail ? new HttpResponse(null, { status: 500 }) : HttpResponse.json([]),
        ),
      );
      renderInApp(<CalendarView />);

      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent("Couldn’t load your check-ins");
      expect(alert).toHaveTextContent("Something went wrong on our side. Try again in a moment.");
      fail = false;
      fireEvent.click(screen.getByRole("button", { name: /Try again/ }));

      expect(await screen.findByRole("button", { name: /^Sunday, November 22:/ })).toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    it("keeps the month's name and arrows working when a month couldn't load", async () => {
      server.use(
        http.get(`${API_URL}/v1/check-ins`, ({ request }) =>
          new URL(request.url).searchParams.get("from") === "2026-11-01"
            ? new HttpResponse(null, { status: 500 })
            : HttpResponse.json([apiCheckIn(checkIn("2026-10-15"))]),
        ),
      );
      renderInApp(<CalendarView />);
      expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t load your check-ins");
      expect(screen.getByRole("heading", { name: "November 2026" })).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Previous month" }));

      expect(await screen.findByRole("button", { name: "Thursday, October 15: good day" })).toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    it("shows grey squares under the new month's name while it loads", async () => {
      let arrive!: () => void;
      const arrived = new Promise<void>((resolve) => {
        arrive = resolve;
      });
      server.use(
        http.get(`${API_URL}/v1/check-ins`, async ({ request }) => {
          if (new URL(request.url).searchParams.get("from") !== "2026-03-01") return HttpResponse.json([]);
          await arrived;
          return HttpResponse.json([apiCheckIn(checkIn("2026-03-14", HARD))]);
        }),
      );
      visit("/calendar?month=2026-03");
      renderInApp(<CalendarView />);

      expect(await screen.findByText("Loading your check-ins")).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "March 2026" })).toBeInTheDocument();
      // No days that look empty while they load
      expect(screen.queryByRole("button", { name: /^Saturday, March 14:/ })).not.toBeInTheDocument();

      arrive();

      expect(await screen.findByRole("button", { name: "Saturday, March 14: hard day" })).toBeInTheDocument();
      expect(screen.queryByText("Loading your check-ins")).not.toBeInTheDocument();
    });

    it("shows a month picked from a loaded year straight away, without loading it again", async () => {
      const asked: string[] = [];
      server.use(
        http.get(`${API_URL}/v1/check-ins`, ({ request }) => {
          const url = new URL(request.url);
          asked.push(`${url.searchParams.get("from")} to ${url.searchParams.get("to")}`);
          return HttpResponse.json([apiCheckIn(checkIn("2026-03-14", HARD))]);
        }),
      );
      renderInApp(<CalendarView />);
      await screen.findByRole("button", { name: /^Sunday, November 22:/ });
      fireEvent.click(screen.getByRole("button", { name: "November 2026" }));
      const panel = screen.getByRole("dialog", { name: "Choose a month" });

      fireEvent.click(await within(panel).findByRole("button", { name: "Mar (March), 1 check-in, 2026" }));

      expect(day("Saturday, March 14")).toHaveAccessibleName("Saturday, March 14: hard day");
      await new Promise((resolve) => setTimeout(resolve, 50));
      // November, October (loaded ahead) and the year: March came with the year
      expect(asked.toSorted()).toEqual([
        "2026-01-01 to 2026-12-31",
        "2026-10-01 to 2026-10-31",
        "2026-11-01 to 2026-11-30",
      ]);
    });

    it("says when Embr can't be reached at all", async () => {
      server.use(http.get(`${API_URL}/v1/check-ins`, () => HttpResponse.error()));
      renderInApp(<CalendarView />);

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Couldn’t reach Embr. Check your internet connection, then try again.",
      );
    });

    it("says so, keeping the check-in, when deleting it fails", async () => {
      server.use(
        http.get(`${API_URL}/v1/check-ins`, () => HttpResponse.json([apiCheckIn(checkIn("2026-11-20", HARD))])),
        http.delete(`${API_URL}/v1/check-ins/2026-11-20`, () => new HttpResponse(null, { status: 500 })),
      );
      renderInApp(<CalendarView />);
      fireEvent.click(await screen.findByRole("button", { name: "Friday, November 20: hard day" }));

      fireEvent.click(screen.getByRole("button", { name: /Delete this check-in/ }));
      fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Couldn’t delete. Something went wrong on our side. Try again in a moment.",
      );
      expect(day("Friday, November 20")).toHaveAccessibleName("Friday, November 20: hard day");
    });

    it("asks to sign in again, instead of trying again, when the sign-in has expired", async () => {
      server.use(http.get(`${API_URL}/v1/check-ins`, () => new HttpResponse(null, { status: 401 })));
      renderInApp(<CalendarView />);

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Your sign-in has expired. Sign in again to see your check-ins.",
      );
      expect(screen.getByRole("link", { name: /Sign in/ })).toHaveAttribute("href", "/sign-in");
      expect(screen.queryByRole("button", { name: /Try again/ })).not.toBeInTheDocument();
    });
  });

  it("shows the calendar's shape while waiting for the browser, and says it's loading", () => {
    const html = renderOnServer(<CalendarView />);

    expect(html).toContain('role="status"');
    expect(html).toContain("Loading your check-ins");
    expect(html).not.toContain("November");
  });
});
