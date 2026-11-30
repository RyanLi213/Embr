import { act } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { signInAs } from "@/test/clerk";
import { renderHookInApp } from "@/test/render";
import { API_URL, apiCheckIn, server } from "@/test/server";

import type { CheckIn } from "./check-in";
import { checkInsKey, yearKey } from "./query-client";
import { loadCheckIns, saveCheckIn } from "./store-load-check-in";
import { useCheckInActions } from "./use-check-in-actions";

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

const NOVEMBER = checkInsKey("user_test", { year: 2026, month: 11 });
const YEAR_2026 = yearKey("user_test", 2026);

describe("useCheckInActions", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  describe("for a guest", () => {
    it("saves and deletes in this browser", async () => {
      const { result } = renderHookInApp(() => useCheckInActions());

      await act(() => result.current.save(checkIn("2026-11-22")));
      expect(loadCheckIns()).toEqual({ "2026-11-22": checkIn("2026-11-22") });

      await act(() => result.current.remove("2026-11-22"));
      expect(loadCheckIns()).toEqual({});
    });

    it("fails as a browser problem when this browser won't save", async () => {
      const { result } = renderHookInApp(() => useCheckInActions());
      const blocked = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new DOMException("Storage is full", "QuotaExceededError");
      });

      await expect(result.current.save(checkIn("2026-11-22"))).rejects.toEqual(
        expect.objectContaining({ problem: "browser" }),
      );
      blocked.mockRestore();
    });
  });

  describe("signed in", () => {
    beforeEach(() => signInAs());

    it("saves to the account and updates the loaded month straight away", async () => {
      const { result, client } = renderHookInApp(() => useCheckInActions());
      client.setQueryData(NOVEMBER, { "2026-11-20": checkIn("2026-11-20") });

      await act(() => result.current.save(checkIn("2026-11-22", { pain: 5 })));

      expect(client.getQueryData(NOVEMBER)).toEqual({
        "2026-11-20": checkIn("2026-11-20"),
        "2026-11-22": checkIn("2026-11-22", { pain: 5 }),
      });
      expect(loadCheckIns()).toEqual({});
    });

    it("deletes from the account and from the loaded month", async () => {
      let deleted = "";
      server.use(
        http.delete(`${API_URL}/v1/check-ins/:date`, ({ params }) => {
          deleted = String(params.date);
          return new HttpResponse(null, { status: 204 });
        }),
      );
      const { result, client } = renderHookInApp(() => useCheckInActions());
      client.setQueryData(NOVEMBER, { "2026-11-20": checkIn("2026-11-20"), "2026-11-22": checkIn("2026-11-22") });

      await act(() => result.current.remove("2026-11-22"));

      expect(deleted).toBe("2026-11-22");
      expect(client.getQueryData(NOVEMBER)).toEqual({ "2026-11-20": checkIn("2026-11-20") });
    });

    it("leaves a month that hasn't been loaded alone, to load fresh later", async () => {
      const { result, client } = renderHookInApp(() => useCheckInActions());

      await act(() => result.current.save(checkIn("2026-11-22")));

      expect(client.getQueryData(NOVEMBER)).toBeUndefined();
      expect(client.getQueryData(YEAR_2026)).toBeUndefined();
    });

    it("updates the loaded year too, so the month picker's numbers stay right", async () => {
      const { result, client } = renderHookInApp(() => useCheckInActions());
      client.setQueryData(YEAR_2026, { "2026-03-14": checkIn("2026-03-14") });

      await act(() => result.current.save(checkIn("2026-11-22")));
      expect(client.getQueryData(YEAR_2026)).toEqual({
        "2026-03-14": checkIn("2026-03-14"),
        "2026-11-22": checkIn("2026-11-22"),
      });

      await act(() => result.current.remove("2026-03-14"));
      expect(client.getQueryData(YEAR_2026)).toEqual({ "2026-11-22": checkIn("2026-11-22") });
    });

    it("fails when the account can't be reached, and changes nothing", async () => {
      server.use(http.put(`${API_URL}/v1/check-ins/:date`, () => HttpResponse.error()));
      saveCheckIn(checkIn("2026-11-01")); // a browser check-in from before signing in
      const { result, client } = renderHookInApp(() => useCheckInActions());
      client.setQueryData(NOVEMBER, {});

      await expect(result.current.save(checkIn("2026-11-22"))).rejects.toThrow();

      expect(client.getQueryData(NOVEMBER)).toEqual({});
      expect(loadCheckIns()).toEqual({ "2026-11-01": checkIn("2026-11-01") });
    });

    it("saves what the API sends back", async () => {
      // For example, the API trims spaces around the note
      server.use(
        http.put(`${API_URL}/v1/check-ins/:date`, () =>
          HttpResponse.json(apiCheckIn(checkIn("2026-11-22", { note: "trimmed" }))),
        ),
      );
      const { result, client } = renderHookInApp(() => useCheckInActions());
      client.setQueryData(NOVEMBER, {});

      await act(() => result.current.save(checkIn("2026-11-22", { note: "  trimmed  " })));

      expect(client.getQueryData(NOVEMBER)).toEqual({ "2026-11-22": checkIn("2026-11-22", { note: "trimmed" }) });
    });
  });
});
