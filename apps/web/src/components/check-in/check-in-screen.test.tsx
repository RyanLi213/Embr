import { focusManager } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { Activity } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { loadCheckIns, saveCheckIn } from "@/lib/store-load-check-in";
import { START_LIMIT_SECONDS } from "@/lib/start-watch";
import { clerkStillLoading, signInAs } from "@/test/clerk";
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

const ALL_ANSWERS = ["A whisper", "A little tight", "Burning bright", "Light", "A good day", "No"];

/** Picks an answer to each question in turn, going on to the next one */
function answer(...answers: string[]) {
  for (const name of answers) {
    fireEvent.click(screen.getByRole("radio", { name }));
    fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
  }
}

/** Taps Finish, and waits for the thank-you */
async function finish() {
  fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));
  await screen.findByRole("heading", { level: 1, name: "You did something kind for yourself." });
}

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

  describe("when the clock passes midnight", () => {
    const TOMORROW = "2026-11-23";
    const NOTE = /Checking in for Sunday, November 22/;
    const startToday = () => screen.queryByRole("button", { name: /Start today’s check-in instead/ });

    beforeEach(() => {
      // The page looks at the clock once a minute, so that timer is faked too
      vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
      vi.setSystemTime(new Date(2026, 10, 22, 23, 58));
    });

    function passMidnight(time = new Date(2026, 10, 23, 0, 1)) {
      act(() => {
        vi.setSystemTime(time);
        vi.advanceTimersByTime(60_000);
      });
    }

    /** The page as Next.js keeps it: hidden once someone leaves, shown again when they come back */
    function renderLeavable(page = <CheckInScreen />) {
      const show = (mode: "visible" | "hidden") => <Activity mode={mode}>{page}</Activity>;
      const { rerender } = renderInApp(show("visible"));
      return { leave: () => rerender(show("hidden")), comeBack: () => rerender(show("visible")) };
    }

    it("keeps today's half-done check-in on the day it was started, and says so", async () => {
      renderInApp(<CheckInScreen />);
      answer("Loud");
      expect(screen.queryByText(NOTE)).not.toBeInTheDocument();

      passMidnight();

      // Same question, and the answers are still there
      expect(heading()).toHaveTextContent("How stiff do you feel?");
      expect(screen.getByText(NOTE)).toBeInTheDocument();
      answer("A little tight", "Burning bright", "Light", "A good day", "No");
      await finish();

      expect(Object.keys(loadCheckIns())).toEqual([TODAY]);
      expect(loadCheckIns()[TODAY].pain).toBe(4);
      // It's a past day now, so the calendar is where it shows: both ways back go there
      expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/calendar?month=2026-11");
      expect(screen.getByRole("link", { name: /Back to calendar/ })).toHaveAttribute(
        "href",
        "/calendar?month=2026-11",
      );
    });

    it("lets a check-in for 7 days ago be finished, instead of turning into too long ago", async () => {
      renderInApp(<CheckInScreen requestedDate="2026-11-15" />);
      answer("Loud");

      passMidnight();

      expect(heading()).toHaveTextContent("How stiff do you feel?");
      // It was opened for that day, so there's no today's check-in to start instead
      expect(startToday()).not.toBeInTheDocument();
      answer("A little tight", "Burning bright", "Light", "A good day", "No");
      await finish();
      expect(Object.keys(loadCheckIns())).toEqual(["2026-11-15"]);
    });

    it("saves changed answers to the day they're for, and Undo puts that day back", async () => {
      saveCheckIn(checkIn({ pain: 4 }));
      renderInApp(<CheckInScreen />);
      fireEvent.click(screen.getByRole("button", { name: /Change answers/ }));

      passMidnight();

      expect(screen.getByText("Changing your check-in for Sunday, November 22")).toBeInTheDocument();
      // Nothing is half done here: going back keeps the saved answers
      expect(startToday()).not.toBeInTheDocument();
      answer("Not there");
      for (let step = 0; step < 5; step += 1) fireEvent.click(screen.getByRole("button", { name: /Continue/ }));
      await finish();
      expect(Object.keys(loadCheckIns())).toEqual([TODAY]);
      expect(loadCheckIns()[TODAY].pain).toBe(1);

      fireEvent.click(screen.getByRole("button", { name: "Undo" }));
      expect(await screen.findByText("Done, it’s back the way it was.")).toBeInTheDocument();
      expect(Object.keys(loadCheckIns())).toEqual([TODAY]);
      expect(loadCheckIns()[TODAY].pain).toBe(4);
    });

    it("goes back from changing yesterday's answers to the new day, keeping the saved ones", () => {
      saveCheckIn(checkIn({ pain: 4 }));
      renderInApp(<CheckInScreen />);
      fireEvent.click(screen.getByRole("button", { name: /Change answers/ }));
      fireEvent.click(screen.getByRole("radio", { name: "Not there" }));
      passMidnight();

      fireEvent.click(screen.getByRole("button", { name: "Back" }));

      expect(heading()).toHaveTextContent("How is your pain today?");
      expect(screen.queryByText(/Changing your check-in/)).not.toBeInTheDocument();
      expect(screen.queryByRole("radio", { checked: true })).not.toBeInTheDocument();
      expect(loadCheckIns()[TODAY].pain).toBe(4);
    });

    it("becomes the new day's check-in if nothing was answered yet", async () => {
      renderInApp(<CheckInScreen />);

      passMidnight();

      expect(screen.queryByText(/Checking in for/)).not.toBeInTheDocument();
      answer(...ALL_ANSWERS);
      await finish();
      expect(Object.keys(loadCheckIns())).toEqual([TOMORROW]);
    });

    it("becomes too long ago if nothing was answered yet for 7 days ago", () => {
      renderInApp(<CheckInScreen requestedDate="2026-11-15" />);

      passMidnight();

      expect(heading()).toHaveTextContent("This day is too long ago to check in");
    });

    it("becomes the new day's check-in when showing today's answers", () => {
      saveCheckIn(checkIn());
      renderInApp(<CheckInScreen />);
      expect(heading()).toHaveTextContent("Here’s how today felt.");

      passMidnight();

      expect(heading()).toHaveTextContent("How is your pain today?");
      expect(loadCheckIns()[TODAY]).toBeDefined();
    });

    it("doesn't change a thank-you that is already on screen", async () => {
      renderInApp(<CheckInScreen />);
      answer(...ALL_ANSWERS);
      await finish();

      passMidnight();

      expect(heading()).toHaveTextContent("You did something kind for yourself.");
      expect(screen.getByRole("link", { name: /Back to home/ })).toHaveAttribute("href", "/");
    });

    it("keeps its day after leaving and coming back the same day", () => {
      const { leave, comeBack } = renderLeavable();
      answer("Loud");
      leave();
      comeBack();
      expect(heading()).toHaveTextContent("How stiff do you feel?");
      expect(screen.queryByText(NOTE)).not.toBeInTheDocument();

      passMidnight();

      expect(heading()).toHaveTextContent("How stiff do you feel?");
      expect(screen.getByText(NOTE)).toBeInTheDocument();
    });

    it("comes back to yesterday's half-done check-in, then to today's once it's finished", async () => {
      const { leave, comeBack } = renderLeavable();
      answer("Loud");
      leave();
      passMidnight(new Date(2026, 10, 23, 8));
      comeBack();

      expect(heading()).toHaveTextContent("How stiff do you feel?");
      expect(screen.getByText(NOTE)).toBeInTheDocument();
      expect(startToday()).toBeInTheDocument();
      answer("A little tight", "Burning bright", "Light", "A good day", "No");
      await finish();
      expect(Object.keys(loadCheckIns())).toEqual([TODAY]);

      leave();
      comeBack();
      expect(heading()).toHaveTextContent("How is your pain today?");
      expect(screen.queryByText(/Checking in for/)).not.toBeInTheDocument();
    });

    it("comes back to today after leaving while changing yesterday's answers", () => {
      saveCheckIn(checkIn({ pain: 4 }));
      const { leave, comeBack } = renderLeavable();
      fireEvent.click(screen.getByRole("button", { name: /Change answers/ }));
      leave();
      passMidnight(new Date(2026, 10, 23, 8));
      comeBack();

      expect(heading()).toHaveTextContent("How is your pain today?");
      expect(screen.queryByText(/Changing your check-in/)).not.toBeInTheDocument();
      expect(screen.queryByRole("radio", { checked: true })).not.toBeInTheDocument();
    });

    it("starts today's check-in instead when asked, dropping yesterday's half-done answers", async () => {
      renderInApp(<CheckInScreen />);
      answer("Loud", "Stiff");
      passMidnight();

      fireEvent.click(startToday()!);

      expect(heading()).toHaveTextContent("How is your pain today?");
      // The button is gone, so focus moves to the question, and screen readers read it out
      expect(heading()).toHaveFocus();
      expect(screen.queryByText(/Checking in for/)).not.toBeInTheDocument();
      expect(screen.queryByRole("radio", { checked: true })).not.toBeInTheDocument();
      answer(...ALL_ANSWERS);
      await finish();
      expect(Object.keys(loadCheckIns())).toEqual([TOMORROW]);
      expect(screen.getByRole("link", { name: /Back to home/ })).toBeInTheDocument();
    });

    it("moves on to today if yesterday was checked in somewhere else meanwhile", () => {
      const { leave, comeBack } = renderLeavable();
      answer("Loud");
      leave();
      passMidnight(new Date(2026, 10, 23, 8));
      act(() => saveCheckIn(checkIn())); // for example from the calendar
      comeBack();

      expect(heading()).toHaveTextContent("How is your pain today?");
      expect(screen.queryByText(/Checking in for/)).not.toBeInTheDocument();
    });

    it("keeps a signed-in person's answers on the last night of the month", async () => {
      vi.setSystemTime(new Date(2026, 10, 30, 23, 58));
      signInAs();
      renderInApp(<CheckInScreen />);
      await screen.findByRole("heading", { level: 1, name: "How is your pain today?" });
      answer("Loud");

      // December's check-ins have never been loaded, and don't need to be yet
      passMidnight(new Date(2026, 11, 1, 0, 1));

      expect(heading()).toHaveTextContent("How stiff do you feel?");
      expect(screen.getByText(/Checking in for Monday, November 30/)).toBeInTheDocument();

      // Starting today's loads December first, then asks the first question
      fireEvent.click(startToday()!);
      expect(screen.getByText("Loading your check-ins")).toBeInTheDocument();
      const question = await screen.findByRole("heading", { level: 1, name: "How is your pain today?" });
      expect(question).toHaveFocus();
    });
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());
    afterEach(() => focusManager.setFocused(undefined));

    it("keeps the answers when reloading in the background fails", async () => {
      renderInApp(<CheckInScreen />);
      await screen.findByRole("heading", { level: 1, name: "How is your pain today?" });
      answer("Loud");

      // Coming back to the tab after a while reloads what's on screen
      let asked = 0;
      server.use(
        http.get(`${API_URL}/v1/check-ins`, () => {
          asked += 1;
          return new HttpResponse(null, { status: 500 });
        }),
      );
      vi.setSystemTime(new Date(2026, 10, 22, 19, 1));
      act(() => {
        focusManager.setFocused(false);
        focusManager.setFocused(true);
      });
      await waitFor(() => expect(asked).toBe(1));
      // Give the failure time to reach the screen
      await act(() => new Promise((resolve) => setTimeout(resolve, 50)));

      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(heading()).toHaveTextContent("How stiff do you feel?");
      fireEvent.click(screen.getByRole("button", { name: "Back" }));
      expect(screen.getByRole("radio", { name: "Loud" })).toBeChecked();
    });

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

  it("shows grey shapes, then says so, when Clerk never starts", () => {
    vi.useFakeTimers({ toFake: ["Date", "setTimeout", "clearTimeout"] });
    clerkStillLoading();
    renderInApp(<CheckInScreen />);
    expect(screen.getByText("Loading your check-ins")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    act(() => vi.advanceTimersByTime(START_LIMIT_SECONDS * 1000));

    expect(screen.getByRole("alert")).toHaveTextContent("Couldn’t start Embr");
    expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
    expect(screen.queryByText("Loading your check-ins")).not.toBeInTheDocument();
  });

  it("shows the card's shape while waiting for the browser, and says it's loading", () => {
    const html = renderOnServer(<CheckInScreen />);

    expect(html).toContain('role="status"');
    expect(html).toContain("Loading your check-ins");
    expect(html).not.toContain("How is your pain today?");
  });
});
