import { useAuth } from "@clerk/nextjs";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";

import { countByMonth, type Month, monthKey } from "./calendar";
import { type Problem, problemOf } from "./problems";
import { checkInsKey, monthQuery, yearQuery } from "./query-client";
import { reloadPage } from "./reload-page";
import { useStartProblem } from "./start-watch";
import {
  type CheckIns,
  loadCheckIns,
  STORAGE_KEY,
  subscribeToCheckIns,
} from "./store-load-check-in";
import { useAccount } from "./use-account";

/** Where a screen's check-ins are up to */
export type CheckInsState =
  | { status: "loading" }
  | { status: "failed"; problem: Problem; retry: () => void }
  | { status: "ready"; checkIns: CheckIns };

// Shared by both kinds of state below
const LOADING = { status: "loading" } as const;

/**
 * The check-ins for the months a screen shows, by day. This is the one place
 * that decides where they come from: a guest's from this browser, a signed-in
 * person's from their account (one month per request, remembered between pages).
 */
export function useCheckIns(months: readonly Month[]): CheckInsState {
  const account = useAccount();
  const startProblem = useStartProblem();
  const browser = useBrowserCheckIns();
  const auth = useAuth();
  const signedIn = account.status === "signed-in";

  // A month not loaded yet counts as loading, so screens show loading shapes
  // instead of the new month looking empty
  const loaded = useQueries({
    queries: months.map((month) => ({ ...monthQuery(auth, month), enabled: signedIn })),
  });

  if (account.status === "loading") {
    return startProblem ? { status: "failed", problem: startProblem, retry: reloadPage } : LOADING;
  }
  if (!signedIn) return browser === null ? LOADING : { status: "ready", checkIns: browser };

  // Only when there's nothing to show: if reloading a month fails, what was
  // loaded before stays on screen (and so do answers being picked)
  const failed = loaded.find((month) => month.isLoadingError);
  if (failed) {
    return {
      status: "failed",
      problem: problemOf(failed.error),
      retry: () => loaded.forEach((month) => month.isError && void month.refetch()),
    };
  }
  if (loaded.some((month) => month.data === undefined)) return LOADING;
  return { status: "ready", checkIns: Object.assign({}, ...loaded.map((month) => month.data)) };
}

/** Where the month picker's numbers (days checked in each month) are up to */
export type MonthCountsState =
  | { status: "loading" }
  | { status: "failed" }
  | { status: "ready"; counts: Record<string, number> };

/**
 * How many days were checked in each month of a year, by month key ("2026-03"),
 * for the month picker. A guest's from this browser; a signed-in person's from
 * their account, the whole year in one request. Each month of that year is then
 * remembered too, so picking one shows it straight away. Nothing loads while
 * `year` is null (the picker is closed).
 */
export function useMonthCounts(year: number | null): MonthCountsState {
  const account = useAccount();
  const browser = useBrowserCheckIns();
  const auth = useAuth();
  const client = useQueryClient();
  const signedIn = account.status === "signed-in";

  const loaded = useQuery({ ...yearQuery(auth, year ?? 0), enabled: signedIn && year !== null });

  // Remember each month of the year that isn't remembered yet, as loaded at the same time
  useEffect(() => {
    if (!loaded.data || year === null) return;
    for (let month = 1; month <= 12; month++) {
      const key = checkInsKey(auth.userId ?? "", { year, month });
      if (client.getQueryData(key) !== undefined) continue;
      const prefix = `${monthKey({ year, month })}-`;
      const days = Object.entries(loaded.data).filter(([date]) => date.startsWith(prefix));
      client.setQueryData<CheckIns>(key, Object.fromEntries(days), { updatedAt: loaded.dataUpdatedAt });
    }
  }, [client, auth.userId, year, loaded.data, loaded.dataUpdatedAt]);

  if (year === null || account.status === "loading") return LOADING;
  if (!signedIn) return browser === null ? LOADING : { status: "ready", counts: countsIn(browser, year) };
  if (loaded.isLoadingError) return { status: "failed" };
  if (loaded.data === undefined) return LOADING;
  return { status: "ready", counts: countsIn(loaded.data, year) };
}

/** Days checked in each month of one year */
function countsIn(checkIns: CheckIns, year: number): Record<string, number> {
  return countByMonth(Object.keys(checkIns).filter((date) => date.startsWith(`${year}-`)));
}

/**
 * Starts loading a month the person is likely to open next (the calendar's
 * previous month), so it shows straight away. Does nothing for guests.
 */
export function usePrefetchMonth(month: Month | null) {
  const client = useQueryClient();
  const auth = useAuth();
  const signedIn = useAccount().status === "signed-in";
  const key = month ? monthKey(month) : null;

  useEffect(() => {
    if (signedIn && month) void client.prefetchQuery(monthQuery(auth, month));
    // The month is named by `key`, so a new object for the same month doesn't reload it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [client, signedIn, auth.userId, key]);
}

// React asks for the browser's check-ins on every render, and needs the very same
// object back while nothing has changed. So remember the last saved text and its result.
let lastSaved: string | null | undefined;
let lastCheckIns: CheckIns = {};

function getSnapshot(): CheckIns {
  let saved: string | null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
  } catch {
    saved = null;
  }
  if (saved !== lastSaved) {
    lastSaved = saved;
    lastCheckIns = loadCheckIns();
  }
  return lastCheckIns;
}

function getServerSnapshot(): null {
  // The server can't see this browser's storage
  return null;
}

/**
 * Every check-in saved in this browser, by day: a guest's, or ones saved before
 * signing in. `null` until the page is running in the browser, so screens can
 * wait instead of flashing wrong content.
 */
export function useBrowserCheckIns(): CheckIns | null {
  return useSyncExternalStore<CheckIns | null>(subscribeToCheckIns, getSnapshot, getServerSnapshot);
}
