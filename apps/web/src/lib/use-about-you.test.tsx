import { act, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { clerkStillLoading, signInAs } from "@/test/clerk";
import { renderHookInApp } from "@/test/render";
import { API_URL, apiAboutYou, server } from "@/test/server";

import type { AboutYou } from "./about-you";
import { aboutYouKey, useAboutYou, useAboutYouActions } from "./use-about-you";

const URL_PATH = `${API_URL}/v1/me/about-you`;

const alexs: AboutYou = { condition: "ra", joints: ["hands_wrists"], topics: ["research_news"] };

/** Answers each load with `answer()`, and counts the loads */
function listenForLoads(answer: () => AboutYou | null) {
  const loads: string[] = [];
  server.use(
    http.get(URL_PATH, () => {
      loads.push("load");
      const saved = answer();
      return HttpResponse.json(saved ? apiAboutYou(saved) : null);
    }),
  );
  return loads;
}

function useBoth() {
  return { state: useAboutYou(), actions: useAboutYouActions() };
}

describe("useAboutYou", () => {
  it("is loading while Clerk starts", () => {
    clerkStillLoading();

    const { result } = renderHookInApp(() => useAboutYou());

    expect(result.current).toEqual({ status: "loading" });
  });

  it("never asks the API for a guest, who has nothing saved", () => {
    const loads = listenForLoads(() => alexs);

    const { result } = renderHookInApp(() => useAboutYou());

    expect(result.current).toEqual({ status: "ready", aboutYou: null });
    expect(loads).toEqual([]);
  });

  it("is loading, then ready with null when nothing is saved", async () => {
    signInAs();
    listenForLoads(() => null);

    const { result } = renderHookInApp(() => useAboutYou());

    expect(result.current).toEqual({ status: "loading" });
    await waitFor(() => expect(result.current).toEqual({ status: "ready", aboutYou: null }));
  });

  it("gives the saved answers", async () => {
    signInAs();
    listenForLoads(() => alexs);

    const { result } = renderHookInApp(() => useAboutYou());

    await waitFor(() => expect(result.current).toEqual({ status: "ready", aboutYou: alexs }));
  });

  it("says what went wrong, and loads again on retry", async () => {
    signInAs();
    let failing = true;
    server.use(
      http.get(URL_PATH, () =>
        failing ? HttpResponse.json({ detail: "down" }, { status: 500 }) : HttpResponse.json(null),
      ),
    );

    const { result } = renderHookInApp(() => useAboutYou());
    await waitFor(() => expect(result.current).toMatchObject({ status: "failed", problem: "server" }));

    failing = false;
    act(() => {
      if (result.current.status === "failed") result.current.retry();
    });

    await waitFor(() => expect(result.current).toEqual({ status: "ready", aboutYou: null }));
  });

  it("is remembered under the person's own ID", async () => {
    signInAs({ id: "user_alex" });
    listenForLoads(() => alexs);

    const { result, client } = renderHookInApp(() => useAboutYou());
    await waitFor(() => expect(result.current.status).toBe("ready"));

    expect(client.getQueryData(aboutYouKey("user_alex"))).toEqual(alexs);
  });

  it("never shows one person's answers to the next person signed in on the same browser", async () => {
    signInAs({ id: "user_alex" });
    let saved: AboutYou | null = alexs;
    listenForLoads(() => saved);
    const { result, rerender } = renderHookInApp(() => useAboutYou());
    await waitFor(() => expect(result.current).toEqual({ status: "ready", aboutYou: alexs }));

    // Alex signs out and Sam signs in, without the page reloading
    saved = null;
    signInAs({ id: "user_sam", fullName: "Sam Example", email: "sam@example.com" });
    rerender();

    expect(result.current).toEqual({ status: "loading" });
    await waitFor(() => expect(result.current).toEqual({ status: "ready", aboutYou: null }));
  });
});

describe("useAboutYouActions", () => {
  it("save sends the answers, and every screen shows them without loading again", async () => {
    signInAs();
    const loads = listenForLoads(() => null);
    const { result } = renderHookInApp(() => useBoth());
    await waitFor(() => expect(result.current.state.status).toBe("ready"));

    await act(() => result.current.actions.save({ ...alexs, joints: ["knees", "hands_wrists"] }));

    // What the API saved (in the lists' order), not what was sent
    await waitFor(() =>
      expect(result.current.state).toEqual({
        status: "ready",
        aboutYou: { ...alexs, joints: ["hands_wrists", "knees"] },
      }),
    );
    expect(loads).toHaveLength(1);
  });

  it("remove deletes them, and every screen shows nothing saved", async () => {
    signInAs();
    listenForLoads(() => alexs);
    const { result } = renderHookInApp(() => useBoth());
    await waitFor(() => expect(result.current.state).toEqual({ status: "ready", aboutYou: alexs }));

    await act(() => result.current.actions.remove());

    await waitFor(() => expect(result.current.state).toEqual({ status: "ready", aboutYou: null }));
  });

  it("throws the problem when saving fails, and keeps what was there", async () => {
    signInAs();
    listenForLoads(() => alexs);
    server.use(http.put(URL_PATH, () => HttpResponse.json({ detail: "expired" }, { status: 401 })));
    const { result } = renderHookInApp(() => useBoth());
    await waitFor(() => expect(result.current.state.status).toBe("ready"));

    await expect(result.current.actions.save({ ...alexs, condition: "oa" })).rejects.toMatchObject({
      problem: "signed-out",
    });
    expect(result.current.state).toEqual({ status: "ready", aboutYou: alexs });
  });

  it("throws the problem when deleting fails, and keeps what was there", async () => {
    signInAs();
    listenForLoads(() => alexs);
    server.use(http.delete(URL_PATH, () => HttpResponse.error()));
    const { result } = renderHookInApp(() => useBoth());
    await waitFor(() => expect(result.current.state.status).toBe("ready"));

    await expect(result.current.actions.remove()).rejects.toMatchObject({ problem: "unreachable" });
    expect(result.current.state).toEqual({ status: "ready", aboutYou: alexs });
  });
});
