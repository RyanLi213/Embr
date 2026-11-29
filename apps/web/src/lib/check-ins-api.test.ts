import type { ApiImportResult } from "@embr/api-client";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { API_URL, apiCheckIn, server } from "@/test/server";

import type { CheckIn } from "./check-in";
import { deleteDay, IMPORT_LIMIT, importCheckIns, loadMonth, saveDay } from "./check-ins-api";
import { CheckInsError } from "./problems";

const checkIn = (date: string, answers: Partial<CheckIn> = {}): CheckIn => ({
  date,
  pain: 2,
  stiffness: 2,
  energy: 4,
  mood: 4,
  overall: 4,
  flare: false,
  note: "walked the dog",
  ...answers,
});

/** Remembers what the fake API received */
type Received = { method: string; url: URL; token: string | null; body: unknown };

function listen(method: "get" | "put" | "delete" | "post", path: string, reply: () => Response) {
  const received: Received[] = [];
  server.use(
    http[method](`${API_URL}${path}`, async ({ request }) => {
      received.push({
        method: request.method,
        url: new URL(request.url),
        token: request.headers.get("Authorization"),
        body: request.method === "GET" || request.method === "DELETE" ? null : await request.json(),
      });
      return reply();
    }),
  );
  return received;
}

describe("loadMonth", () => {
  it("asks for the whole month with the sign-in token, and files the answers by day", async () => {
    const received = listen("get", "/v1/check-ins", () =>
      HttpResponse.json([apiCheckIn(checkIn("2026-11-03")), apiCheckIn(checkIn("2026-11-20"))]),
    );

    const month = await loadMonth("test-token", { year: 2026, month: 11 });

    expect(received[0].token).toBe("Bearer test-token");
    expect(received[0].url.searchParams.get("from")).toBe("2026-11-01");
    expect(received[0].url.searchParams.get("to")).toBe("2026-11-30");
    // The website's own shape: the API's extra details are left out
    expect(month).toEqual({
      "2026-11-03": checkIn("2026-11-03"),
      "2026-11-20": checkIn("2026-11-20"),
    });
  });

  it("knows how long each month is, even February in a leap year", async () => {
    const received = listen("get", "/v1/check-ins", () => HttpResponse.json([]));

    await loadMonth("test-token", { year: 2028, month: 2 });

    expect(received[0].url.searchParams.get("to")).toBe("2028-02-29");
  });
});

describe("saveDay", () => {
  it("sends the answers to that day's address, saying which questions were answered", async () => {
    const received = listen("put", "/v1/check-ins/2026-11-22", () =>
      HttpResponse.json(apiCheckIn(checkIn("2026-11-22", { pain: 5 }))),
    );

    const saved = await saveDay("test-token", checkIn("2026-11-22", { pain: 5 }));

    expect(received[0].token).toBe("Bearer test-token");
    expect(received[0].body).toEqual({
      questions_version: 1,
      pain: 5,
      stiffness: 2,
      energy: 4,
      mood: 4,
      overall: 4,
      flare: false,
      note: "walked the dog",
    });
    expect(saved).toEqual(checkIn("2026-11-22", { pain: 5 }));
  });
});

describe("deleteDay", () => {
  it("deletes that day's check-in with the sign-in token", async () => {
    const received = listen("delete", "/v1/check-ins/2026-11-22", () => new HttpResponse(null, { status: 204 }));

    await deleteDay("test-token", "2026-11-22");

    expect(received).toHaveLength(1);
    expect(received[0].token).toBe("Bearer test-token");
  });
});

describe("importCheckIns", () => {
  it("sends every check-in with its day, and gives back what moved and what differed", async () => {
    const received = listen("post", "/v1/check-ins/import", () =>
      HttpResponse.json<ApiImportResult>({
        imported: ["2026-11-21"],
        conflicts: [apiCheckIn(checkIn("2026-11-22", { pain: 1 }))],
      }),
    );

    const result = await importCheckIns("test-token", [checkIn("2026-11-21"), checkIn("2026-11-22")]);

    expect(received[0].token).toBe("Bearer test-token");
    expect(received[0].body).toEqual({
      check_ins: [
        expect.objectContaining({ date: "2026-11-21", questions_version: 1, pain: 2 }),
        expect.objectContaining({ date: "2026-11-22", questions_version: 1, pain: 2 }),
      ],
    });
    expect(result).toEqual({
      imported: ["2026-11-21"],
      conflicts: [checkIn("2026-11-22", { pain: 1 })],
    });
  });

  it("sends more than the API's limit in several parts, and adds up the results", async () => {
    const received = listen("post", "/v1/check-ins/import", () =>
      HttpResponse.json<ApiImportResult>({ imported: ["2026-01-01"], conflicts: [] }),
    );
    const many = Array.from({ length: IMPORT_LIMIT + 5 }, (_, i) => checkIn(`day-${i}`));

    const result = await importCheckIns("test-token", many);

    const sizes = received.map((call) => (call.body as { check_ins: unknown[] }).check_ins.length);
    expect(sizes).toEqual([IMPORT_LIMIT, 5]);
    expect(result.imported).toEqual(["2026-01-01", "2026-01-01"]);
  });

  it("sends nothing when there's nothing to move", async () => {
    const received = listen("post", "/v1/check-ins/import", () => HttpResponse.json({}));

    expect(await importCheckIns("test-token", [])).toEqual({ imported: [], conflicts: [] });
    expect(received).toHaveLength(0);
  });
});

describe("when the API refuses or can't be reached", () => {
  const refuse = (status: number) => () => new HttpResponse(null, { status });

  // An expired sign-in is the person's to fix; anything else Embr answers with is on our side
  it.each([
    [401, "signed-out"],
    [404, "server"],
    [422, "server"],
    [500, "server"],
  ])("each call fails on a %i answer, as a %s problem", async (status, problem) => {
    listen("get", "/v1/check-ins", refuse(status));
    listen("put", "/v1/check-ins/2026-11-22", refuse(status));
    listen("delete", "/v1/check-ins/2026-11-22", refuse(status));
    listen("post", "/v1/check-ins/import", refuse(status));
    const failure = expect.objectContaining({ problem, status });

    await expect(loadMonth("t", { year: 2026, month: 11 })).rejects.toEqual(failure);
    await expect(saveDay("t", checkIn("2026-11-22"))).rejects.toEqual(failure);
    await expect(deleteDay("t", "2026-11-22")).rejects.toEqual(failure);
    await expect(importCheckIns("t", [checkIn("2026-11-22")])).rejects.toEqual(failure);
  });

  it("each call fails as unreachable when no answer comes back (no internet)", async () => {
    server.use(
      http.get(`${API_URL}/v1/check-ins`, () => HttpResponse.error()),
      http.put(`${API_URL}/v1/check-ins/2026-11-22`, () => HttpResponse.error()),
      http.delete(`${API_URL}/v1/check-ins/2026-11-22`, () => HttpResponse.error()),
      http.post(`${API_URL}/v1/check-ins/import`, () => HttpResponse.error()),
    );
    const unreachable = expect.objectContaining({ problem: "unreachable", status: undefined });

    await expect(loadMonth("t", { year: 2026, month: 11 })).rejects.toEqual(unreachable);
    await expect(saveDay("t", checkIn("2026-11-22"))).rejects.toEqual(unreachable);
    await expect(deleteDay("t", "2026-11-22")).rejects.toEqual(unreachable);
    await expect(importCheckIns("t", [checkIn("2026-11-22")])).rejects.toEqual(unreachable);
    await expect(loadMonth("t", { year: 2026, month: 11 })).rejects.toBeInstanceOf(CheckInsError);
  });
});
