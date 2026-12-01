import { act, fireEvent, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckIn } from "@/lib/check-in";
import { saveCheckIn } from "@/lib/store-load-check-in";
import { START_LIMIT_SECONDS } from "@/lib/start-watch";
import { clerkStillLoading, signInAs } from "@/test/clerk";
import { renderInApp, renderOnServer } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import { TodayCard } from "./today-card";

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

describe("TodayCard", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 10, 22, 19));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("invites a check-in when there is none for today", () => {
    saveCheckIn(checkIn("2026-11-21")); // yesterday's doesn't count
    renderInApp(<TodayCard />);

    expect(screen.getByRole("heading", { name: "Take a moment for you" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Start today’s check-in/ })).toHaveAttribute(
      "href",
      "/check-in",
    );
  });

  it("shows today's check-in as done, with a one-line summary", () => {
    saveCheckIn(checkIn("2026-11-22"));
    renderInApp(<TodayCard />);

    expect(
      screen.getByRole("heading", { name: "You showed up for yourself today." }),
    ).toBeInTheDocument();
    expect(screen.getByText("Pain was a whisper and your mood felt light.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /View today’s check-in/ })).toHaveAttribute(
      "href",
      "/check-in",
    );
  });

  it("says so when Clerk never starts", () => {
    vi.useFakeTimers({ toFake: ["Date", "setTimeout", "clearTimeout"] });
    clerkStillLoading();
    renderInApp(<TodayCard />);

    act(() => vi.advanceTimersByTime(START_LIMIT_SECONDS * 1000));

    expect(screen.getByRole("heading", { name: "Couldn’t start Embr" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Try again/ })).toBeInTheDocument();
  });

  it("stays hidden on the server until the browser's check-ins are known, showing grey shapes instead", () => {
    const html = renderOnServer(<TodayCard />);
    expect(html).toContain("opacity-0");
    expect(html).toContain("Loading your check-ins");
  });

  it("shows today from the account once signed in", async () => {
    signInAs();
    server.use(http.get(`${API_URL}/v1/check-ins`, () => HttpResponse.json([apiCheckIn(checkIn("2026-11-22"))])));
    renderInApp(<TodayCard />);

    expect(
      await screen.findByRole("heading", { name: "You showed up for yourself today." }),
    ).toBeInTheDocument();
  });

  it("says so, and tries again, when the account's check-ins couldn't load", async () => {
    signInAs();
    let fail = true;
    server.use(
      http.get(`${API_URL}/v1/check-ins`, () =>
        fail ? new HttpResponse(null, { status: 500 }) : HttpResponse.json([]),
      ),
    );
    renderInApp(<TodayCard />);

    expect(await screen.findByRole("heading", { name: "Couldn’t load your check-ins" })).toBeInTheDocument();
    expect(screen.getByText("Something went wrong on our side. Try again in a moment.")).toBeInTheDocument();
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));

    expect(await screen.findByRole("heading", { name: "Take a moment for you" })).toBeInTheDocument();
  });
});
