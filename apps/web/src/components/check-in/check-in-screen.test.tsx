import { fireEvent, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { Activity } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { loadCheckIns, saveCheckIn } from "@/lib/store-load-check-in";
import { signInAs } from "@/test/clerk";
import { renderInApp, renderOnServer } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import { CheckInScreen } from "./check-in-screen";

const TODAY = "2026-11-22";

const checkIn = (answers: Partial<CheckIn> = {}): CheckIn => ({
  date: TODAY,
  pain: 2,
  stiffness: 2,
  energy: 4,
  mood: 4,
  overall: 4,
  flare: false,
  note: "",
  ...answers,
});

const heading = () => screen.getByRole("heading", { level: 1 });

describe("CheckInScreen", () => {
  beforeEach(() => {
    localStorage.clear();
    // Only the clock is faked, so everything else runs as normal
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 10, 22, 19)); // 7 pm on November 22
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("starts the check-in when there is none for today", () => {
    saveCheckIn(checkIn({ date: "2026-11-21" })); // yesterday's doesn't count
    renderInApp(<CheckInScreen />);

    expect(heading()).toHaveTextContent("How is your pain today?");
  });

  it("thanks the person once the check-in is saved", async () => {
    renderInApp(<CheckInScreen />);

    for (const answer of ["A whisper", "A little tight", "Burning bright", "Light", "A good day", "No"]) {
      fireEvent.click(screen.getByRole("radio", { name: answer }));
      fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
    }
    fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

    const thanks = await screen.findByRole("heading", { level: 1, name: "You did something kind for yourself." });
    // Focus moves to it just after it appears (so screen readers announce it), so wait for that
    await waitFor(() => expect(thanks).toHaveFocus());
    expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: /Back to home/ })).toHaveAttribute("href", "/");
  });

  it("shows today's answers when already checked in", () => {
    saveCheckIn(checkIn({ pain: 4, flare: true, note: "Busy day" }));
    renderInApp(<CheckInScreen />);

    expect(heading()).toHaveTextContent("Here’s how today felt.");
    expect(
      screen.getByText("Pain was loud and your mood felt light. You marked it as a flare day."),
    ).toBeInTheDocument();
    expect(screen.getByText("Loud")).toBeInTheDocument();
    expect(screen.getByText("Busy day")).toBeInTheDocument();
    expect(screen.getByText("Today’s colour: Flare")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/");
    // One way back is enough: no second "Back to home" button at the bottom
    expect(screen.queryByRole("link", { name: /Back to home/ })).not.toBeInTheDocument();
  });

  it("lets today's answers be changed, starting from them", () => {
    saveCheckIn(checkIn({ pain: 4 }));
    renderInApp(<CheckInScreen />);

    fireEvent.click(screen.getByRole("button", { name: /Change answers/ }));
    expect(heading()).toHaveTextContent("How is your pain today?");
    expect(screen.getByRole("radio", { name: "Loud" })).toBeChecked();

    // Back from the first question returns to the summary, not home
    fireEvent.click(screen.getByRole("button", { name: /Back/ }));
    expect(heading()).toHaveTextContent("Here’s how today felt.");
  });

  // Found by the end-to-end test: Next.js hides a page you leave (with
  // React's <Activity>) and shows it again, state and all, when you return
  it("shows today's answers, not the thank-you, when coming back after finishing", async () => {
    const { rerender } = renderInApp(
      <Activity mode="visible">
        <CheckInScreen />
      </Activity>,
    );
    for (const answer of ["A whisper", "A little tight", "Burning bright", "Light", "A good day", "No"]) {
      fireEvent.click(screen.getByRole("radio", { name: answer }));
      fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
    }
    fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "You did something kind for yourself." })).toBeInTheDocument();

    // Leave the page, then come back
    rerender(
      <Activity mode="hidden">
        <CheckInScreen />
      </Activity>,
    );
    rerender(
      <Activity mode="visible">
        <CheckInScreen />
      </Activity>,
    );
    expect(heading()).toHaveTextContent("Here’s how today felt.");
  });

  it("changing answers offers an Undo that puts the old ones back", async () => {
    saveCheckIn(checkIn({ pain: 4 }));
    renderInApp(<CheckInScreen />);

    fireEvent.click(screen.getByRole("button", { name: /Change answers/ }));
    fireEvent.click(screen.getByRole("radio", { name: "Not there" }));
    for (let step = 0; step < 6; step += 1) fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
    fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

    expect(await screen.findByRole("status")).toHaveTextContent("Check-in for Sunday, November 22 updated.");
    expect(loadCheckIns()[TODAY].pain).toBe(1);

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(loadCheckIns()[TODAY].pain).toBe(4));
    expect(screen.getByRole("status")).toHaveTextContent("Done, it’s back the way it was.");
  });

  it("deletes today's check-in after asking, then starts a new one", async () => {
    saveCheckIn(checkIn());
    renderInApp(<CheckInScreen />);

    fireEvent.click(screen.getByRole("button", { name: /Delete this check-in/ }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));

    expect(await screen.findByRole("heading", { level: 1, name: "How is your pain today?" })).toBeInTheDocument();
    expect(loadCheckIns()).toEqual({});
  });

  describe("a past day, opened from the calendar", () => {
    it("shows that day's answers, going back to the calendar", () => {
      saveCheckIn(checkIn({ date: "2026-11-20", pain: 4 }));
      renderInApp(<CheckInScreen requestedDate="2026-11-20" />);

      expect(heading()).toHaveTextContent("Here’s how that day felt.");
      expect(screen.getByText("Friday, November 20")).toBeInTheDocument();
      expect(screen.getByText("The day’s colour: Good")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/calendar?month=2026-11");
      // The Back link is the only way back: no second "Back to calendar" beside the answers
      expect(screen.queryByRole("link", { name: /Back to calendar/ })).not.toBeInTheDocument();
    });

    it("goes back to the calendar on that day's month, however long ago", async () => {
      saveCheckIn(checkIn({ date: "2026-03-14" }));
      renderInApp(<CheckInScreen requestedDate="2026-03-14" />);

      expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/calendar?month=2026-03");

      // Changing the answers and finishing goes back there too
      fireEvent.click(screen.getByRole("button", { name: /Change answers/ }));
      for (let question = 0; question < 6; question++) {
        fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
      }
      fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));
      expect(await screen.findByRole("link", { name: /Back to calendar/ })).toHaveAttribute(
        "href",
        "/calendar?month=2026-03",
      );
    });

    it("opens straight into changing the answers when asked", () => {
      saveCheckIn(checkIn({ date: "2026-11-20", pain: 4 }));
      renderInApp(<CheckInScreen requestedDate="2026-11-20" startChanging />);

      expect(screen.getByRole("radio", { name: "Loud" })).toBeChecked();
      expect(screen.getByText("Changing your check-in for Friday, November 20")).toBeInTheDocument();
    });

    it("lets a missed day in the last 7 days be checked in, then goes back to the calendar", async () => {
      renderInApp(<CheckInScreen requestedDate="2026-11-15" />);

      expect(screen.getByText(/Checking in for Sunday, November 15/)).toBeInTheDocument();
      for (const answer of ["A whisper", "A little tight", "Burning bright", "Light", "A good day", "No"]) {
        fireEvent.click(screen.getByRole("radio", { name: answer }));
        fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
      }
      fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

      expect(await screen.findByRole("link", { name: /Back to calendar/ })).toHaveAttribute(
        "href",
        "/calendar?month=2026-11",
      );
      expect(loadCheckIns()["2026-11-15"]).toBeDefined();
    });

    it("says a day with no check-in more than 7 days ago is too long ago", () => {
      renderInApp(<CheckInScreen requestedDate="2026-11-14" />);

      expect(heading()).toHaveTextContent("This day is too long ago to check in");
      expect(screen.queryByRole("radio")).not.toBeInTheDocument();
      // Both ways back go to the calendar, on that day's month
      expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/calendar?month=2026-11");
      expect(screen.getByRole("link", { name: /Back to calendar/ })).toHaveAttribute(
        "href",
        "/calendar?month=2026-11",
      );
    });

    it.each(["2026-11-23", "not-a-day", "2026-02-30"])(
      "treats a future or made-up day (%s) as today",
      (requestedDate) => {
        renderInApp(<CheckInScreen requestedDate={requestedDate} />);

        expect(heading()).toHaveTextContent("How is your pain today?");
        expect(screen.queryByText(/Checking in for/)).not.toBeInTheDocument();
      },
    );
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());

    it("shows today's answers from the account", async () => {
      server.use(
        http.get(`${API_URL}/v1/check-ins`, () => HttpResponse.json([apiCheckIn(checkIn({ pain: 4 }))])),
      );
      renderInApp(<CheckInScreen />);

      expect(await screen.findByRole("heading", { level: 1, name: "Here’s how today felt." })).toBeInTheDocument();
      expect(screen.getByText("Loud")).toBeInTheDocument();
    });

    it("says so when the account's check-ins couldn't load", async () => {
      server.use(http.get(`${API_URL}/v1/check-ins`, () => new HttpResponse(null, { status: 500 })));
      renderInApp(<CheckInScreen />);

      expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t load your check-ins");
    });
  });

  it("shows the card's shape while waiting for the browser, and says it's loading", () => {
    const html = renderOnServer(<CheckInScreen />);

    expect(html).toContain('role="status"');
    expect(html).toContain("Loading your check-ins");
    expect(html).not.toContain("How is your pain today?");
  });
});
