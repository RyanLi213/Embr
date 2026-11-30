import { fireEvent, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { loadCheckIns } from "@/lib/store-load-check-in";
import { signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import { CheckInFlow } from "./check-in-flow";

const DATE = "2026-11-22";

/** The answers in what the website sent the API, as a website check-in */
function checkInFrom(sent: unknown): CheckIn {
  const { pain, stiffness, energy, mood, overall, flare, note } = sent as CheckIn;
  return { date: DATE, pain, stiffness, energy, mood, overall, flare, note };
}

const pick = (answer: string) => fireEvent.click(screen.getByRole("radio", { name: answer }));
const continueButton = () => screen.getByRole("button", { name: /Continue/ });
const heading = () => screen.getByRole("heading", { level: 1 });

/** Answers every question, ending on the note */
function answerEverything() {
  for (const answer of ["A whisper", "A little tight", "Burning bright", "Light", "A good day", "No"]) {
    pick(answer);
    fireEvent.click(continueButton());
  }
}

describe("CheckInFlow", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("starts on the first question with nothing picked, and Continue off", () => {
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);

    expect(heading()).toHaveTextContent("How is your pain today?");
    expect(screen.getByText("Question 1 of 6")).toBeInTheDocument();
    for (const radio of screen.getAllByRole("radio")) expect(radio).not.toBeChecked();
    expect(continueButton()).toBeDisabled();
  });

  it("turns Continue on once an answer is picked", () => {
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);

    pick("A whisper");
    expect(screen.getByRole("radio", { name: "A whisper" })).toBeChecked();
    expect(continueButton()).toBeEnabled();
  });

  it("moves focus to each new question, so screen readers read it out", () => {
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);

    pick("A whisper");
    fireEvent.click(continueButton());
    expect(heading()).toHaveTextContent("How stiff do you feel?");
    expect(heading()).toHaveFocus();
  });

  it("keeps the answers when going back", () => {
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);

    pick("A whisper");
    fireEvent.click(continueButton());
    fireEvent.click(screen.getByRole("button", { name: /Back/ }));

    expect(heading()).toHaveTextContent("How is your pain today?");
    expect(screen.getByRole("radio", { name: "A whisper" })).toBeChecked();
  });

  it("asks about a flare after the five questions, then for a note", () => {
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);

    for (const answer of ["A whisper", "A little tight", "Burning bright", "Light", "A good day"]) {
      pick(answer);
      fireEvent.click(continueButton());
    }
    expect(heading()).toHaveTextContent("Is today a flare day?");
    expect(screen.getByText("Question 6 of 6")).toBeInTheDocument();
    expect(continueButton()).toBeDisabled();

    pick("No");
    fireEvent.click(continueButton());
    expect(heading()).toHaveTextContent("Anything else you want to remember?");
    expect(screen.getByText("One last thing")).toBeInTheDocument();
  });

  it("saves every answer when finished", async () => {
    const onSaved = vi.fn();
    renderInApp(<CheckInFlow date={DATE} onSaved={onSaved} />);

    answerEverything();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Took a gentle walk" } });
    fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

    await waitFor(() => expect(onSaved).toHaveBeenCalledOnce());
    expect(loadCheckIns()[DATE]).toEqual({
      date: DATE,
      pain: 2,
      stiffness: 2,
      energy: 4,
      mood: 4,
      overall: 4,
      flare: false,
      note: "Took a gentle walk",
    });
  });

  it("stops the note at 240 characters", () => {
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);
    answerEverything();

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "a".repeat(300) } });
    expect(screen.getByRole("textbox")).toHaveValue("a".repeat(240));
    expect(screen.getByText("240/240")).toBeInTheDocument();
  });

  it("explains and keeps the answers when the browser won't save", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage is blocked");
    });
    const onSaved = vi.fn();
    renderInApp(<CheckInFlow date={DATE} onSaved={onSaved} />);

    answerEverything();
    fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn’t save your check-in");
    expect(onSaved).not.toHaveBeenCalled();
    expect(heading()).toHaveTextContent("Anything else you want to remember?");
  });

  it("starts with the saved answers when changing them", () => {
    const saved: CheckIn = {
      date: DATE,
      pain: 4,
      stiffness: 2,
      energy: 4,
      mood: 4,
      overall: 4,
      flare: true,
      note: "Busy day",
    };
    renderInApp(<CheckInFlow date={DATE} initial={saved} onSaved={vi.fn()} onExit={vi.fn()} />);

    expect(screen.getByRole("radio", { name: "Loud" })).toBeChecked();
    expect(continueButton()).toBeEnabled();
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());

    it("saves to the account, not this browser, saying which questions were answered", async () => {
      let sent: unknown;
      server.use(
        http.put(`${API_URL}/v1/check-ins/${DATE}`, async ({ request }) => {
          sent = await request.json();
          return HttpResponse.json(apiCheckIn({ ...checkInFrom(sent), date: DATE }));
        }),
      );
      const onSaved = vi.fn();
      renderInApp(<CheckInFlow date={DATE} onSaved={onSaved} />);

      answerEverything();
      fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

      await waitFor(() => expect(onSaved).toHaveBeenCalledOnce());
      expect(sent).toEqual({
        questions_version: 1,
        pain: 2,
        stiffness: 2,
        energy: 4,
        mood: 4,
        overall: 4,
        flare: false,
        note: "",
      });
      expect(loadCheckIns()).toEqual({});
    });

    it("shows it's saving, and can't be tapped twice", async () => {
      let calls = 0;
      let finishSaving = () => {};
      server.use(
        http.put(`${API_URL}/v1/check-ins/${DATE}`, async ({ request }) => {
          calls += 1;
          const body = await request.json();
          await new Promise<void>((resolve) => (finishSaving = resolve));
          return HttpResponse.json(apiCheckIn({ ...checkInFrom(body), date: DATE }));
        }),
      );
      const onSaved = vi.fn();
      renderInApp(<CheckInFlow date={DATE} onSaved={onSaved} />);
      answerEverything();

      fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));
      const saving = await screen.findByRole("button", { name: "Saving…" });
      expect(saving).toBeDisabled();
      fireEvent.click(saving);

      await waitFor(() => expect(calls).toBe(1));
      finishSaving();
      await waitFor(() => expect(onSaved).toHaveBeenCalledOnce());
      expect(calls).toBe(1);
    });

    it("keeps the answers and says so when the save fails, so it can be tried again", async () => {
      server.use(http.put(`${API_URL}/v1/check-ins/${DATE}`, () => HttpResponse.error()));
      const onSaved = vi.fn();
      renderInApp(<CheckInFlow date={DATE} onSaved={onSaved} />);
      answerEverything();

      fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Couldn’t save. Couldn’t reach Embr. Check your internet connection, then try again. Your answers are still here.",
      );
      expect(onSaved).not.toHaveBeenCalled();
      // Still on the last step, ready to try again
      expect(screen.getByRole("button", { name: /Finish check-in/ })).toBeEnabled();
    });

    it("says it's on our side when Embr answers with an error", async () => {
      server.use(http.put(`${API_URL}/v1/check-ins/${DATE}`, () => new HttpResponse(null, { status: 500 })));
      renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);
      answerEverything();

      fireEvent.click(screen.getByRole("button", { name: /Finish check-in/ }));

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Couldn’t save. Something went wrong on our side. Try again in a moment. Your answers are still here.",
      );
    });
  });

  it("says which day a past check-in is for, since the questions say 'today'", () => {
    const { unmount } = renderInApp(<CheckInFlow date="2026-11-20" isPast onSaved={vi.fn()} />);
    // The whole line: which day, in bold, then how to answer
    expect(screen.getByText(/Checking in for Friday, November 20/).closest("p")).toHaveTextContent(
      "Checking in for Friday, November 20 · Answer for how that day was, as best you remember.",
    );
    // Back goes to the calendar, on the month the day was opened from
    expect(screen.getByRole("link", { name: /Back/ })).toHaveAttribute("href", "/calendar?month=2026-11");
    unmount();

    const saved: CheckIn = { date: "2026-11-20", pain: 3, stiffness: 2, energy: 4, mood: 4, overall: 4, flare: false, note: "" };
    renderInApp(<CheckInFlow date="2026-11-20" isPast initial={saved} onSaved={vi.fn()} onExit={vi.fn()} />);
    expect(screen.getByText("Changing your check-in for Friday, November 20")).toBeInTheDocument();
  });

  it("goes home from the first question, or back where it came from when changing answers", () => {
    const { unmount } = renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} />);
    expect(screen.getByRole("link", { name: /Back/ })).toHaveAttribute("href", "/");
    unmount();

    const onExit = vi.fn();
    renderInApp(<CheckInFlow date={DATE} onSaved={vi.fn()} onExit={onExit} />);
    fireEvent.click(screen.getByRole("button", { name: /Back/ }));
    expect(onExit).toHaveBeenCalledOnce();
  });
});
