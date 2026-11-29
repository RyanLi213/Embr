import { useAuth } from "@clerk/nextjs";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";

import { type Month, monthKey } from "./calendar";
import { type Problem, problemOf } from "./problems";
import { monthQuery } from "./query-client";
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

const LOADING: CheckInsState = { status: "loading" };

/**
 * The check-ins for the months a screen shows, by day. This is the one place
 * that decides where they come from: a guest's from this browser, a signed-in
 * person's from their account (one month per request, remembered between pages).
 */
export function useCheckIns(months: readonly Month[]): CheckInsState {
  const account = useAccount();
  const browser = useBrowserCheckIns();
  const auth = useAuth();
  const signedIn = account.status === "signed-in";

  const loaded = useQueries({
    queries: months.map((month) => ({
      ...monthQuery(auth, month),
      enabled: signedIn,
      // While a new month loads (the calendar's arrows), keep showing the last one
      // instead of a blank screen, but never anyone else's check-ins
      placeholderData: (previous: CheckIns | undefined, previousQuery?: { queryKey: readonly unknown[] }) =>
        previousQuery?.queryKey[1] === auth.userId ? previous : undefined,
    })),
  });

  if (account.status === "loading") return LOADING;
  if (!signedIn) return browser === null ? LOADING : { status: "ready", checkIns: browser };

  const failed = loaded.find((month) => month.isError);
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
