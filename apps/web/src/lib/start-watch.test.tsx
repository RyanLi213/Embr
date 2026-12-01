import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clerkStillLoading, resetFakeClerk } from "@/test/clerk";

import { START_LIMIT_SECONDS, StartProvider, useStartProblem } from "./start-watch";

const wait = (seconds: number) => act(() => vi.advanceTimersByTime(seconds * 1000));

describe("useStartProblem", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("is nothing when Clerk starts as usual, however long the page stays open", () => {
    const { result } = renderHook(useStartProblem, { wrapper: StartProvider });

    wait(60);

    expect(result.current).toBeNull();
  });

  it("gives Clerk some time before saying it didn't start", () => {
    clerkStillLoading();
    const { result } = renderHook(useStartProblem, { wrapper: StartProvider });

    wait(START_LIMIT_SECONDS - 1);
    expect(result.current).toBeNull();

    wait(1);
    expect(result.current).toBe("not-started");
  });

  it.each([
    {
      how: "refuses to be read",
      block: () => {
        vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
          throw new DOMException("blocked", "SecurityError");
        });
      },
    },
    // Android's built-in browser, inside an app that left storage off
    { how: "isn't there at all", block: () => vi.stubGlobal("localStorage", null) },
  ])("says the browser is blocking storage when it $how", ({ block }) => {
    clerkStillLoading();
    const { result } = renderHook(useStartProblem, { wrapper: StartProvider });
    block();

    wait(START_LIMIT_SECONDS);

    expect(result.current).toBe("storage-blocked");
  });

  it("goes away by itself when Clerk starts late", () => {
    clerkStillLoading();
    const { result, rerender } = renderHook(useStartProblem, { wrapper: StartProvider });
    wait(START_LIMIT_SECONDS);
    expect(result.current).toBe("not-started");

    resetFakeClerk(); // started
    rerender();

    expect(result.current).toBeNull();
  });

  it("gives Clerk the full time again if it has to start over", () => {
    clerkStillLoading();
    const { result, rerender } = renderHook(useStartProblem, { wrapper: StartProvider });
    wait(START_LIMIT_SECONDS);
    resetFakeClerk();
    rerender();

    // For a moment while someone signs in or out, Clerk isn't ready again
    clerkStillLoading();
    rerender();
    wait(START_LIMIT_SECONDS - 1);

    expect(result.current).toBeNull();
  });
});
