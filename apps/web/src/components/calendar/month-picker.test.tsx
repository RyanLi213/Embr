import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { saveCheckIn } from "@/lib/store-load-check-in";
import { signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import { MonthPicker } from "./month-picker";

const checkIn = (date: string): CheckIn => ({
  date,
  pain: 2,
  stiffness: 2,
  energy: 4,
  mood: 4,
  overall: 4,
  flare: false,
  note: "",
});

const NOVEMBER = { year: 2026, month: 11 };
const MARCH = { year: 2026, month: 3 };

/** Shows the picker for a month, with today in November 2026. Gives back what it was asked to show. */
function renderPicker(month = NOVEMBER) {
  const onPick = vi.fn();
  renderInApp(<MonthPicker month={month} thisMonth={NOVEMBER} onPick={onPick} />);
  return onPick;
}

const monthName = () => screen.getByRole("button", { expanded: false });
const panel = () => screen.getByRole("dialog", { name: "Choose a month" });
const month = (name: string) => within(panel()).getByRole("button", { name });

/** Taps the month's name above the calendar, and gives back the panel it opens */
function openPicker() {
  fireEvent.click(monthName());
  return panel();
}

describe("MonthPicker", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("shows the month's name, and says it opens a choice of months", () => {
    renderPicker();

    expect(monthName()).toHaveAccessibleName("November 2026");
    expect(monthName()).toHaveAccessibleDescription("Choose a month");
  });

  it("opens the year of the month on screen, with that month marked and focused", async () => {
    renderPicker(MARCH);

    const opened = openPicker();

    expect(opened).toHaveTextContent("2026");
    expect(within(opened).getAllByRole("button", { name: /2026/ })).toHaveLength(12);
    expect(month("Mar (March) 2026")).toHaveAttribute("aria-current", "true");
    expect(month("Apr (April) 2026")).not.toHaveAttribute("aria-current");
    await waitFor(() => expect(month("Mar (March) 2026")).toHaveFocus());
  });

  it("shows how many days were checked in each month, and nothing for months with none", () => {
    saveCheckIn(checkIn("2026-03-01"));
    saveCheckIn(checkIn("2026-03-14"));
    saveCheckIn(checkIn("2026-11-22"));
    renderPicker();

    openPicker();

    expect(month("Mar (March), 2 check-ins, 2026")).toHaveTextContent("Mar 2");
    expect(month("Nov (November), 1 check-in, 2026")).toHaveTextContent("Nov 1");
    expect(month("Jun (June) 2026")).toHaveTextContent(/^Jun$/);
    expect(panel()).toHaveTextContent("Numbers: days checked in");
  });

  it("shows the picked month, and closes", async () => {
    saveCheckIn(checkIn("2026-03-14"));
    const onPick = renderPicker();
    openPicker();

    fireEvent.click(month("Mar (March), 1 check-in, 2026"));

    expect(onPick).toHaveBeenCalledWith(MARCH);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("doesn't offer months still to come", () => {
    renderPicker();
    openPicker();

    expect(month("Dec (December) 2026")).toBeDisabled();
    expect(month("Nov (November) 2026")).toBeEnabled();
    expect(within(panel()).getByRole("button", { name: "Next year" })).toBeDisabled();
  });

  it("goes back a year, with that year's numbers, and forward again", () => {
    saveCheckIn(checkIn("2025-07-04"));
    renderPicker();
    openPicker();

    fireEvent.click(within(panel()).getByRole("button", { name: "Previous year" }));

    expect(panel()).toHaveTextContent("2025");
    expect(month("Jul (July), 1 check-in, 2025")).toBeEnabled();
    expect(month("Dec (December) 2025")).toBeEnabled();
    fireEvent.click(within(panel()).getByRole("button", { name: "Next year" }));
    expect(month("Nov (November) 2026")).toBeInTheDocument();
  });

  it("goes back years without a limit", () => {
    const onPick = renderPicker();
    openPicker();

    for (let i = 0; i < 10; i++) fireEvent.click(within(panel()).getByRole("button", { name: "Previous year" }));
    fireEvent.click(month("May 2016"));

    expect(onPick).toHaveBeenCalledWith({ year: 2016, month: 5 });
  });

  it("goes back to this month in one tap, but not when already on it", () => {
    const onPick = renderPicker(MARCH);
    openPicker();

    fireEvent.click(within(panel()).getByRole("button", { name: "This month" }));
    expect(onPick).toHaveBeenCalledWith(NOVEMBER);
  });

  it("has nothing to jump to with This month while on this month", () => {
    renderPicker();
    openPicker();

    expect(within(panel()).getByRole("button", { name: "This month" })).toBeDisabled();
  });

  it("closes with Escape, back on the month's name, and opens again at the month on screen", async () => {
    renderPicker();
    openPicker();
    fireEvent.click(within(panel()).getByRole("button", { name: "Previous year" }));

    fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await waitFor(() => expect(monthName()).toHaveFocus());
    expect(openPicker()).toHaveTextContent("2026");
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());

    it("loads the year's numbers only once opened, in one request", async () => {
      const asked: string[] = [];
      server.use(
        http.get(`${API_URL}/v1/check-ins`, ({ request }) => {
          const url = new URL(request.url);
          asked.push(`${url.searchParams.get("from")} to ${url.searchParams.get("to")}`);
          return HttpResponse.json([apiCheckIn(checkIn("2026-03-14"))]);
        }),
      );
      renderPicker();
      await new Promise((resolve) => setTimeout(resolve, 50));
      expect(asked).toEqual([]);

      openPicker();

      // Months show straight away; the numbers follow
      expect(month("Mar (March) 2026")).toBeEnabled();
      expect(await within(panel()).findByRole("button", { name: "Mar (March), 1 check-in, 2026" })).toBeInTheDocument();
      expect(asked).toEqual(["2026-01-01 to 2026-12-31"]);
    });

    it("says so when the numbers couldn't load, and still lets a month be picked", async () => {
      server.use(http.get(`${API_URL}/v1/check-ins`, () => new HttpResponse(null, { status: 500 })));
      const onPick = renderPicker();
      openPicker();

      expect(await within(panel()).findByText("Couldn’t load how many days you checked in.")).toBeInTheDocument();
      fireEvent.click(month("Mar (March) 2026"));
      expect(onPick).toHaveBeenCalledWith(MARCH);
    });
  });
});
