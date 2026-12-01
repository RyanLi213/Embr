import type { QueryClient } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clerkStillLoading, fakeClerk, resetFakeClerk, signInAs } from "@/test/clerk";
import { renderHookInApp } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import type { CheckIn } from "./check-in";
import { checkInsKey, yearKey } from "./query-client";
import { START_LIMIT_SECONDS } from "./start-watch";
import { saveCheckIn } from "./store-load-check-in";
import { useBrowserCheckIns, useCheckIns, useMonthCounts, usePrefetchMonth } from "./use-check-ins";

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

/** Reloads everything loaded so far, and gives the result time to reach the screen */
async function reloadAndSettle(client: QueryClient) {
  await act(async () => {
    await client.refetchQueries();
    await new Promise((resolve) => setTimeout(resolve, 50));
  });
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

  it("says so when Clerk never starts, instead of loading forever, and carries on if it starts late", () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      saveCheckIn(checkIn("2026-11-22"));
      clerkStillLoading();
      const { result, rerender } = renderHookInApp(() => useCheckIns([NOVEMBER]));
      expect(result.current).toEqual({ status: "loading" });

      act(() => vi.advanceTimersByTime(START_LIMIT_SECONDS * 1000));
      expect(result.current).toMatchObject({ status: "failed", problem: "not-started" });

      resetFakeClerk(); // started, as a guest
      rerender();
      expect(result.current).toMatchObject({ status: "ready" });
    } finally {
      vi.useRealTimers();
    }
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

  it("keeps a month that has loaded when reloading it fails", async () => {
    signInAs();
    listenForMonths(() => [checkIn("2026-11-22")]);
    const { result, client } = renderHookInApp(() => useCheckIns([NOVEMBER]));
    await waitFor(() => expect(result.current.status).toBe("ready"));

    server.use(http.get(`${API_URL}/v1/check-ins`, () => new HttpResponse(null, { status: 500 })));
    await reloadAndSettle(client);

    expect(client.getQueryState(checkInsKey("user_test", NOVEMBER))?.status).toBe("error");
    expect(result.current).toEqual({
      status: "ready",
      checkIns: { "2026-11-22": expect.objectContaining(checkIn("2026-11-22")) },
    });
  });

  it("fails if Clerk has no token (signed out meanwhile)", async () => {
    signInAs();
    fakeClerk.getToken.mockImplementation(async () => null);

    const { result } = renderHookInApp(() => useCheckIns([NOVEMBER]));

    await waitFor(() => expect(result.current.status).toBe("failed"));
  });

  it("is loading while a newly asked-for month loads, instead of showing the last month's days", async () => {
    signInAs();
    listenForMonths((from) => (from === "2026-11-01" ? [checkIn("2026-11-30")] : []));
    let months = [NOVEMBER];
    const { result, rerender } = renderHookInApp(() => useCheckIns(months));
    await waitFor(() => expect(result.current.status).toBe("ready"));

    months = [DECEMBER];
    rerender();

    expect(result.current).toEqual({ status: "loading" });
    await waitFor(() => expect(result.current).toEqual({ status: "ready", checkIns: {} }));
  });
});

describe("useMonthCounts", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("counts a guest's days in each month of the year, from this browser", () => {
    saveCheckIn(checkIn("2026-03-01"));
    saveCheckIn(checkIn("2026-03-14"));
    saveCheckIn(checkIn("2026-11-22"));
    saveCheckIn(checkIn("2025-03-02")); // another year: not counted
    const asked = listenForMonths();

    const { result } = renderHookInApp(() => useMonthCounts(2026));

    expect(result.current).toEqual({ status: "ready", counts: { "2026-03": 2, "2026-11": 1 } });
    expect(asked).toEqual([]);
  });

  it("loads nothing while the picker is closed", async () => {
    signInAs();
    const asked = listenForMonths();

    const { result } = renderHookInApp(() => useMonthCounts(null));

    expect(result.current).toEqual({ status: "loading" });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(asked).toEqual([]);
  });

  it("loads a signed-in person's whole year in one request, and counts it", async () => {
    signInAs();
    const asked: string[] = [];
    server.use(
      http.get(`${API_URL}/v1/check-ins`, ({ request }) => {
        const url = new URL(request.url);
        asked.push(`${url.searchParams.get("from")} to ${url.searchParams.get("to")}`);
        return HttpResponse.json([checkIn("2026-03-14"), checkIn("2026-03-15"), checkIn("2026-11-22")].map(apiCheckIn));
      }),
    );

    const { result } = renderHookInApp(() => useMonthCounts(2026));

    expect(result.current).toEqual({ status: "loading" });
    await waitFor(() =>
      expect(result.current).toEqual({ status: "ready", counts: { "2026-03": 2, "2026-11": 1 } }),
    );
    expect(asked).toEqual(["2026-01-01 to 2026-12-31"]);
  });

  it("remembers each month of the loaded year, but never replaces a month already loaded", async () => {
    signInAs();
    listenForMonths(() => [checkIn("2026-03-14"), checkIn("2026-11-22")]);
    const { result, client } = renderHookInApp(() => useMonthCounts(2026));
    const loadedEarlier = { "2026-11-21": checkIn("2026-11-21") };
    client.setQueryData(checkInsKey("user_test", NOVEMBER), loadedEarlier);

    await waitFor(() => expect(result.current.status).toBe("ready"));

    await waitFor(() =>
      expect(client.getQueryData(checkInsKey("user_test", { year: 2026, month: 3 }))).toEqual({
        "2026-03-14": checkIn("2026-03-14"),
      }),
    );
    expect(client.getQueryData(checkInsKey("user_test", { year: 2026, month: 6 }))).toEqual({});
    expect(client.getQueryData(checkInsKey("user_test", NOVEMBER))).toBe(loadedEarlier);
  });

  it("keeps a year that has loaded when reloading it fails", async () => {
    signInAs();
    listenForMonths(() => [checkIn("2026-03-14")]);
    const { result, client } = renderHookInApp(() => useMonthCounts(2026));
    await waitFor(() => expect(result.current.status).toBe("ready"));

    server.use(http.get(`${API_URL}/v1/check-ins`, () => new HttpResponse(null, { status: 500 })));
    await reloadAndSettle(client);

    expect(client.getQueryState(yearKey("user_test", 2026))?.status).toBe("error");
    expect(result.current).toEqual({ status: "ready", counts: { "2026-03": 1 } });
  });

  it("says it failed when the year couldn't load", async () => {
    signInAs();
    server.use(http.get(`${API_URL}/v1/check-ins`, () => new HttpResponse(null, { status: 500 })));

    const { result } = renderHookInApp(() => useMonthCounts(2026));

    await waitFor(() => expect(result.current).toEqual({ status: "failed" }));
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
