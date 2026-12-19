import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { API_URL, apiNewsCard, server } from "@/test/server";

import { loadNewsForYou } from "./news-api";
import { CheckInsError } from "./problems";

const URL_PATH = `${API_URL}/v1/news/for-you`;

describe("loadNewsForYou", () => {
  it("gives the picks, asking with the sign-in token", async () => {
    const tokens: (string | null)[] = [];
    server.use(
      http.get(URL_PATH, ({ request }) => {
        tokens.push(request.headers.get("Authorization"));
        return HttpResponse.json([apiNewsCard()]);
      }),
    );

    expect(await loadNewsForYou("test-token")).toEqual([apiNewsCard()]);
    expect(tokens).toEqual(["Bearer test-token"]);
  });

  it("throws when the API refuses", async () => {
    server.use(http.get(URL_PATH, () => new HttpResponse(null, { status: 401 })));

    await expect(loadNewsForYou("test-token")).rejects.toBeInstanceOf(CheckInsError);
  });
});
