import { waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { signInAs } from "@/test/clerk";
import { renderHookInApp } from "@/test/render";
import { API_URL, apiNewsCard, server } from "@/test/server";

import { newsForYouKey, useNewsForYou } from "./use-news-for-you";

const URL_PATH = `${API_URL}/v1/news/for-you`;

describe("useNewsForYou", () => {
  it("is loading, then ready with the picks", async () => {
    signInAs();
    server.use(http.get(URL_PATH, () => HttpResponse.json([apiNewsCard()])));

    const { result } = renderHookInApp(() => useNewsForYou());

    expect(result.current).toEqual({ status: "loading" });
    await waitFor(() => expect(result.current).toEqual({ status: "ready", picks: [apiNewsCard()] }));
  });

  it("says it failed when the picks can't load", async () => {
    signInAs();
    server.use(http.get(URL_PATH, () => new HttpResponse(null, { status: 500 })));

    const { result } = renderHookInApp(() => useNewsForYou());

    await waitFor(() => expect(result.current).toEqual({ status: "failed" }));
  });

  it("remembers the picks under the person's own ID", async () => {
    signInAs();
    server.use(http.get(URL_PATH, () => HttpResponse.json([apiNewsCard()])));

    const { result, client } = renderHookInApp(() => useNewsForYou());

    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(client.getQueryData(newsForYouKey("user_test"))).toEqual([apiNewsCard()]);
  });
});
