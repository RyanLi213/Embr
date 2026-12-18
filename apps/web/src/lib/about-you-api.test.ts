import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { API_URL, apiAboutYou, server } from "@/test/server";

import type { AboutYou } from "./about-you";
import { deleteAboutYou, loadAboutYou, saveAboutYou } from "./about-you-api";
import { CheckInsError } from "./problems";

const URL_PATH = `${API_URL}/v1/me/about-you`;

const answers: AboutYou = { condition: "oa", joints: ["knees", "hips"], topics: ["gadgets_tools"] };

/** Remembers what the fake API received */
type Received = { token: string | null; body: unknown };

function listen(method: "get" | "put" | "delete", reply: () => Response) {
  const received: Received[] = [];
  server.use(
    http[method](URL_PATH, async ({ request }) => {
      received.push({
        token: request.headers.get("Authorization"),
        body: request.method === "PUT" ? await request.json() : null,
      });
      return reply();
    }),
  );
  return received;
}

describe("loadAboutYou", () => {
  it("gives null when nothing is saved, asking with the sign-in token", async () => {
    const received = listen("get", () => HttpResponse.json(null));

    expect(await loadAboutYou("test-token")).toBeNull();
    expect(received[0].token).toBe("Bearer test-token");
  });

  it("gives the saved answers, without the API's extra details", async () => {
    listen("get", () => HttpResponse.json(apiAboutYou(answers)));

    expect(await loadAboutYou("test-token")).toEqual(answers);
  });
});

describe("saveAboutYou", () => {
  it("sends the answers with the sign-in token, and gives back what was saved", async () => {
    const received = listen("put", () => HttpResponse.json(apiAboutYou({ ...answers, joints: ["knees"] })));

    const saved = await saveAboutYou("test-token", answers);

    expect(received[0]).toEqual({ token: "Bearer test-token", body: answers });
    expect(saved).toEqual({ ...answers, joints: ["knees"] });
  });
});

describe("deleteAboutYou", () => {
  it("asks the API to delete them, with the sign-in token", async () => {
    const received = listen("delete", () => new HttpResponse(null, { status: 204 }));

    await deleteAboutYou("test-token");

    expect(received).toEqual([{ token: "Bearer test-token", body: null }]);
  });
});

describe("when it doesn't work", () => {
  const refuse = (status: number) => () => HttpResponse.json({ detail: "nope" }, { status });

  it.each([
    [401, "signed-out"],
    [404, "server"],
    [422, "server"],
    [500, "server"],
  ])("each call fails on a %i answer, as a %s problem", async (status, problem) => {
    listen("get", refuse(status));
    listen("put", refuse(status));
    listen("delete", refuse(status));
    const failure = expect.objectContaining({ problem, status });

    await expect(loadAboutYou("t")).rejects.toEqual(failure);
    await expect(saveAboutYou("t", answers)).rejects.toEqual(failure);
    await expect(deleteAboutYou("t")).rejects.toEqual(failure);
  });

  it("each call fails as unreachable when no answer comes back (no internet)", async () => {
    listen("get", () => HttpResponse.error());
    listen("put", () => HttpResponse.error());
    listen("delete", () => HttpResponse.error());
    const unreachable = expect.objectContaining({ problem: "unreachable", status: undefined });

    await expect(loadAboutYou("t")).rejects.toEqual(unreachable);
    await expect(saveAboutYou("t", answers)).rejects.toEqual(unreachable);
    await expect(deleteAboutYou("t")).rejects.toEqual(unreachable);
    await expect(loadAboutYou("t")).rejects.toBeInstanceOf(CheckInsError);
  });
});
