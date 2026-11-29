import { act, renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clerkStillLoading, fakeClerk, signInAs } from "@/test/clerk";
import { renderHookInApp } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import type { CheckIn } from "./check-in";
import { saveCheckIn } from "./store-load-check-in";
import { useBrowserCheckIns, useCheckIns, usePrefetchMonth } from "./use-check-ins";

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

const NOVEMBER = { year: 2026, month: 11 };
const DECEMBER = { year: 2026, month: 12 };

/** Every month the fake API was asked for, with the sign-in header it got */
function listenForMonths(answer: (from: string) => CheckIn[] = () => []) {
  const asked: { from: string | null; token: string | null }[] = [];
  server.use(
    http.get(`${API_URL}/v1/check-ins`, ({ request }) => {
      const from = new URL(request.url).searchParams.get("from");
      asked.push({ from, token: request.headers.get("Authorization") });
      return HttpResponse.json(answer(from ?? "").map(apiCheckIn));
    }),
  );
  return asked;
}

describe("useCheckIns", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("gives a guest this browser's check-ins, without asking the API", () => {
    saveCheckIn(checkIn("2026-11-22"));
    const asked = listenForMonths();

    const { result } = renderHookInApp(() => useCheckIns([NOVEMBER]));

    expect(result.current).toEqual({ status: "ready", checkIns: { "2026-11-22": checkIn("2026-11-22") } });
    expect(asked).toEqual([]);
  });

  it("is loading while Clerk starts, so nobody's check-ins flash up", () => {
    clerkStillLoading();

    const { result } = renderHookInApp(() => useCheckIns([NOVEMBER]));

    expect(result.current).toEqual({ status: "loading" });
  });

  it("gives a signed-in person their account's check-ins, one request per month, never the browser's", async () => {
    saveCheckIn(checkIn("2026-11-21")); // from before signing in: not shown
    signInAs();
    const asked = listenForMonths((from) =>
      from === "2026-11-01" ? [checkIn("2026-11-30")] : [checkIn("2026-12-01", { flare: true })],
    );

    const { result } = renderHookInApp(() => useCheckIns([NOVEMBER, DECEMBER]));

    expect(result.current).toEqual({ status: "loading" });
    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(result.current).toEqual({
      status: "ready",
      checkIns: {
        "2026-11-30": checkIn("2026-11-30"),
        "2026-12-01": checkIn("2026-12-01", { flare: true }),
      },
    });
    expect(asked).toEqual([
      { from: "2026-11-01", token: "Bearer test-token" },
      { from: "2026-12-01", token: "Bearer test-token" },
    ]);
  });

  it("remembers a loaded month, so another screen doesn't ask again", async () => {
    signInAs();
    const asked = listenForMonths();
    const { result, rerender } = renderHookInApp(() => useCheckIns([NOVEMBER]));
    await waitFor(() => expect(result.current.status).toBe("ready"));

    rerender();

    expect(asked).toHaveLength(1);
  });

  it("says it failed, and tries again when asked", async () => {
    signInAs();
    let fail = true;
    server.use(
      http.get(`${API_URL}/v1/check-ins`, () =>
        fail ? new HttpResponse(null, { status: 500 }) : HttpResponse.json([apiCheckIn(checkIn("2026-11-22"))]),
      ),
    );
    const { result } = renderHookInApp(() => useCheckIns([NOVEMBER]));
    await waitFor(() => expect(result.current.status).toBe("failed"));

    fail = false;
    act(() => {
      if (result.current.status === "failed") result.current.retry();
    });

    await waitFor(() => expect(result.current.status).toBe("ready"));
  });

  it("fails if Clerk has no token (signed out meanwhile)", async () => {
    signInAs();
    fakeClerk.getToken.mockImplementation(async () => null);

    const { result } = renderHookInApp(() => useCheckIns([NOVEMBER]));

    await waitFor(() => expect(result.current.status).toBe("failed"));
  });
});

describe("usePrefetchMonth", () => {
  it("loads the month ahead for a signed-in person", async () => {
    signInAs();
    const asked = listenForMonths();

    renderHookInApp(() => usePrefetchMonth(NOVEMBER));

    await waitFor(() => expect(asked).toEqual([{ from: "2026-11-01", token: "Bearer test-token" }]));
  });

  it("does nothing for a guest, or without a month", async () => {
    const asked = listenForMonths();

    renderHookInApp(() => usePrefetchMonth(NOVEMBER));
    signInAs();
    renderHookInApp(() => usePrefetchMonth(null));

    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(asked).toEqual([]);
  });
});

describe("useBrowserCheckIns", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("has no check-ins when the browser blocks storage", () => {
    saveCheckIn(checkIn("2026-11-22"));
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("storage is blocked");
    });
    const { result } = renderHook(() => useBrowserCheckIns());
    expect(result.current).toEqual({});
  });

  it("starts empty, and updates straight after a save", () => {
    const { result } = renderHook(() => useBrowserCheckIns());
    expect(result.current).toEqual({});

    act(() => saveCheckIn(checkIn("2026-11-22")));
    expect(result.current).toEqual({ "2026-11-22": checkIn("2026-11-22") });
  });

  it("gives back the very same object while nothing changes", () => {
    saveCheckIn(checkIn("2026-11-22"));
    const { result, rerender } = renderHook(() => useBrowserCheckIns());
    const first = result.current;

    rerender();
    expect(result.current).toBe(first);
  });

  it("is not known yet on the server", () => {
    function Probe() {
      return <p>{useBrowserCheckIns() === null ? "not known yet" : "known"}</p>;
    }
    expect(renderToString(<Probe />)).toContain("not known yet");
  });
});
