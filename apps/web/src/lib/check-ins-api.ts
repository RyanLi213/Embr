import type { ApiCheckIn, ApiCheckInAnswers } from "@embr/api-client";

import { api, refused, send, signedIn } from "./api";
import { monthRange, type Month, yearRange } from "./calendar";
import { type CheckIn, checkInSchema } from "./check-in";
import { QUESTIONS_VERSION } from "./check-in-questions";
import type { CheckIns } from "./store-load-check-in";

/**
 * The one place the website talks to the API about check-ins. Every call
 * proves who is signed in with Clerk's token; screens never call the API
 * themselves, they go through `use-check-ins.ts`.
 */

/** The most check-ins one import can send (the API's limit) */
export const IMPORT_LIMIT = 1000;

/** What moving a browser's check-ins into the account did */
export type ImportResult = {
  /** Days moved from the browser into the account */
  imported: string[];
  /** The account's own version of each day that was in both and differed */
  conflicts: CheckIn[];
};

/** The website's shape of a check-in. The API's extra details (like when it was saved) are left out. */
function fromApi(saved: ApiCheckIn): CheckIn {
  return checkInSchema.parse(saved);
}

/** The API's shape: the answers (the day goes in the address), plus which set of questions was answered */
function answersOf({ pain, stiffness, energy, mood, overall, flare, note }: CheckIn): ApiCheckInAnswers {
  return { questions_version: QUESTIONS_VERSION, pain, stiffness, energy, mood, overall, flare, note };
}

function byDay(checkIns: CheckIn[]): CheckIns {
  return Object.fromEntries(checkIns.map((checkIn) => [checkIn.date, checkIn]));
}

/** Every check-in from one day to another (at most a year: the API's limit), by day */
async function loadDays(token: string, range: { from: string; to: string }): Promise<CheckIns> {
  const { data, response } = await send("Loading check-ins", () =>
    api.GET("/v1/check-ins", { params: { query: range }, ...signedIn(token) }),
  );
  if (!data) throw refused("Loading check-ins", response);
  return byDay(data.map(fromApi));
}

/** Every check-in in one month, by day */
export async function loadMonth(token: string, month: Month): Promise<CheckIns> {
  return loadDays(token, monthRange(month));
}

/** Every check-in in one year, by day: one request, even in a leap year */
export async function loadYear(token: string, year: number): Promise<CheckIns> {
  return loadDays(token, yearRange(year));
}

/** Saves one day's check-in, replacing any earlier one, and gives back what was saved */
export async function saveDay(token: string, checkIn: CheckIn): Promise<CheckIn> {
  const { data, response } = await send("Saving the check-in", () =>
    api.PUT("/v1/check-ins/{date}", {
      params: { path: { date: checkIn.date } },
      body: answersOf(checkIn),
      ...signedIn(token),
    }),
  );
  if (!data) throw refused("Saving the check-in", response);
  return fromApi(data);
}

/** Deletes one day's check-in. Deleting a day that's already gone is fine. */
export async function deleteDay(token: string, date: string): Promise<void> {
  const { response } = await send("Deleting the check-in", () =>
    api.DELETE("/v1/check-ins/{date}", { params: { path: { date } }, ...signedIn(token) }),
  );
  if (!response.ok) throw refused("Deleting the check-in", response);
}

/**
 * Moves check-ins saved in a browser into the account. More than the API's
 * limit are sent in several parts. Safe to repeat: days already moved are skipped.
 */
export async function importCheckIns(token: string, checkIns: CheckIn[]): Promise<ImportResult> {
  const result: ImportResult = { imported: [], conflicts: [] };
  for (let start = 0; start < checkIns.length; start += IMPORT_LIMIT) {
    const part = checkIns.slice(start, start + IMPORT_LIMIT);
    const { data, response } = await send("Moving check-ins", () =>
      api.POST("/v1/check-ins/import", {
        body: { check_ins: part.map((checkIn) => ({ ...answersOf(checkIn), date: checkIn.date })) },
        ...signedIn(token),
      }),
    );
    if (!data) throw refused("Moving check-ins", response);
    result.imported.push(...data.imported);
    result.conflicts.push(...data.conflicts.map(fromApi));
  }
  return result;
}
