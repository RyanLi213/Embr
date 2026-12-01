import type { ApiImportResult } from "@embr/api-client";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { loadCheckIns, saveCheckIn } from "@/lib/store-load-check-in";
import { START_LIMIT_SECONDS } from "@/lib/start-watch";
import { clerkStillLoading, signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import { MoveScreen } from "./move-screen";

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

/** The fake API answers imports with this, and remembers what it was sent */
function importAnswers(result: ApiImportResult | (() => Response)) {
  const sent: string[][] = [];
  server.use(
    http.post(`${API_URL}/v1/check-ins/import`, async ({ request }) => {
      const { check_ins } = (await request.json()) as { check_ins: { date: string }[] };
      sent.push(check_ins.map((day) => day.date).sort());
      return typeof result === "function" ? result() : HttpResponse.json(result);
    }),
  );
  return sent;
}

/** Remembers every day saved to the account, with its pain answer */
function listenForSaves() {
  const saved: { date: string; pain: number }[] = [];
  server.use(
    http.put(`${API_URL}/v1/check-ins/:date`, async ({ params, request }) => {
      const answers = (await request.json()) as CheckIn;
      const date = String(params.date);
      saved.push({ date, pain: answers.pain });
      return HttpResponse.json(apiCheckIn({ ...answers, date }));
    }),
  );
  return saved;
}

const heading = () => screen.getByRole("heading", { level: 1 });

describe("MoveScreen", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("shows grey shapes, then says so, when Clerk never starts", () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      clerkStillLoading();
      renderInApp(<MoveScreen />);
      expect(screen.getByText("Loading your check-ins")).toBeInTheDocument();

      act(() => vi.advanceTimersByTime(START_LIMIT_SECONDS * 1000));

      expect(screen.getByRole("alert")).toHaveTextContent("Couldn’t start Embr");
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks a guest to sign in first", () => {
    saveCheckIn(checkIn("2026-11-20"));
    renderInApp(<MoveScreen />);

    expect(heading()).toHaveTextContent("Sign in to move your check-ins");
    expect(screen.getByRole("link", { name: /Sign in/ })).toHaveAttribute("href", "/sign-in");
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());

    it("says when there's nothing to move", () => {
      renderInApp(<MoveScreen />);

      expect(heading()).toHaveTextContent("Nothing to move");
    });

    it("moves every new day in once, then empties this browser", async () => {
      saveCheckIn(checkIn("2026-11-20"));
      saveCheckIn(checkIn("2026-11-21"));
      const sent = importAnswers({ imported: ["2026-11-20", "2026-11-21"], conflicts: [] });
      const { rerender } = renderInApp(<MoveScreen />);
      rerender(<MoveScreen />);

      expect(
        await screen.findByRole("heading", { level: 1, name: "Your check-ins are in your account" }),
      ).toBeInTheDocument();
      expect(screen.getByText(/Moved 2 check-ins from this browser/)).toBeInTheDocument();
      expect(sent).toEqual([["2026-11-20", "2026-11-21"]]);
      expect(loadCheckIns()).toEqual({});
    });

    it("says nothing needed to move when the account already had the same check-ins", async () => {
      saveCheckIn(checkIn("2026-11-20"));
      importAnswers({ imported: [], conflicts: [] });
      renderInApp(<MoveScreen />);

      expect(
        await screen.findByText("Your account already had these check-ins, so nothing needed to move."),
      ).toBeInTheDocument();
      expect(loadCheckIns()).toEqual({});
    });

    it("asks about each day that differs, most recent first, keeping the one chosen", async () => {
      saveCheckIn(checkIn("2026-11-20", { pain: 5 }));
      saveCheckIn(checkIn("2026-11-21"));
      saveCheckIn(checkIn("2026-11-22", { pain: 5, note: "Typed in a hurry" }));
      importAnswers({
        imported: ["2026-11-21"],
        conflicts: [apiCheckIn(checkIn("2026-11-20", { pain: 1 })), apiCheckIn(checkIn("2026-11-22", { pain: 1 }))],
      });
      const saved = listenForSaves();
      renderInApp(<MoveScreen />);

      // Nov 21 moved in and left the browser; the two that differ wait
      const question = await screen.findByRole("heading", {
        level: 1,
        name: "You have 2 saved check-ins for Sunday, November 22",
      });
      // Focus moves to it just after it appears (so screen readers announce it), so wait for that
      await waitFor(() => expect(question).toHaveFocus());
      expect(screen.getByText("Moved 1 check-in into your account.")).toBeInTheDocument();
      expect(screen.getByText("Day 1 of 2")).toBeInTheDocument();
      expect(Object.keys(loadCheckIns())).toEqual(["2026-11-20", "2026-11-22"]);

      // Both versions, in words
      const account = screen.getByRole("article", { name: "In your account" });
      const browser = screen.getByRole("article", { name: "Saved in this browser" });
      expect(within(account).getByText("Pain").nextSibling).toHaveTextContent("Not there");
      expect(within(browser).getByText("Pain").nextSibling).toHaveTextContent("Overwhelming");
      expect(browser).toHaveTextContent("“Typed in a hurry”");

      // Keep this browser's for Nov 22: it's saved to the account
      fireEvent.click(within(browser).getByRole("button", { name: "Keep this one" }));
      expect(
        await screen.findByRole("heading", { level: 1, name: "You have 2 saved check-ins for Friday, November 20" }),
      ).toBeInTheDocument();
      expect(saved).toEqual([{ date: "2026-11-22", pain: 5 }]);
      expect(screen.getByText("Day 2 of 2")).toBeInTheDocument();
      // Only one left, so no "for all days" choice
      expect(screen.queryByRole("button", { name: "Keep all from my account" })).not.toBeInTheDocument();

      // Keep the account's for Nov 20: nothing to save
      fireEvent.click(
        within(screen.getByRole("article", { name: "In your account" })).getByRole("button", {
          name: "Keep this one",
        }),
      );
      expect(
        await screen.findByRole("heading", { level: 1, name: "Your check-ins are in your account" }),
      ).toBeInTheDocument();
      expect(saved).toHaveLength(1);
      expect(loadCheckIns()).toEqual({});
    });

    it.each([
      { choice: "Keep all from my account", saves: [] },
      {
        choice: "Use all from this browser",
        saves: [
          { date: "2026-11-22", pain: 5 },
          { date: "2026-11-20", pain: 5 },
        ],
      },
    ])("can choose for every day at once: $choice", async ({ choice, saves }) => {
      saveCheckIn(checkIn("2026-11-20", { pain: 5 }));
      saveCheckIn(checkIn("2026-11-22", { pain: 5 }));
      importAnswers({
        imported: [],
        conflicts: [apiCheckIn(checkIn("2026-11-20", { pain: 1 })), apiCheckIn(checkIn("2026-11-22", { pain: 1 }))],
      });
      const saved = listenForSaves();
      renderInApp(<MoveScreen />);

      fireEvent.click(await screen.findByRole("button", { name: choice }));

      expect(
        await screen.findByRole("heading", { level: 1, name: "Your check-ins are in your account" }),
      ).toBeInTheDocument();
      expect(saved).toEqual(saves);
      expect(loadCheckIns()).toEqual({});
    });

    it("keeps everything in this browser when moving fails, and tries again", async () => {
      saveCheckIn(checkIn("2026-11-20"));
      let fail = true;
      importAnswers(() =>
        fail
          ? new HttpResponse(null, { status: 500 })
          : HttpResponse.json<ApiImportResult>({ imported: ["2026-11-20"], conflicts: [] }),
      );
      renderInApp(<MoveScreen />);

      expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t move your check-ins");
      expect(loadCheckIns()).toEqual({ "2026-11-20": checkIn("2026-11-20") });

      fail = false;
      fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
      expect(
        await screen.findByRole("heading", { level: 1, name: "Your check-ins are in your account" }),
      ).toBeInTheDocument();
    });

    it("stays on the day, saying so, when keeping the browser's version fails", async () => {
      saveCheckIn(checkIn("2026-11-22", { pain: 5 }));
      importAnswers({ imported: [], conflicts: [apiCheckIn(checkIn("2026-11-22", { pain: 1 }))] });
      server.use(http.put(`${API_URL}/v1/check-ins/:date`, () => HttpResponse.error()));
      renderInApp(<MoveScreen />);

      const browser = await screen.findByRole("article", { name: "Saved in this browser" });
      fireEvent.click(within(browser).getByRole("button", { name: "Keep this one" }));

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Couldn’t save. Couldn’t reach Embr. Check your internet connection, then try again.",
      );
      expect(heading()).toHaveTextContent("You have 2 saved check-ins for Sunday, November 22");
      // Not settled, so it's still in the browser for next time
      await waitFor(() => expect(loadCheckIns()["2026-11-22"]).toBeDefined());
    });
  });
});
