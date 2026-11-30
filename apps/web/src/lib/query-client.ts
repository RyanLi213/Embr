import { QueryClient, queryOptions } from "@tanstack/react-query";

import { type Month, monthKey } from "./calendar";
import { loadMonth, loadYear } from "./check-ins-api";
import { CheckInsError, isWorthRetrying } from "./problems";

/**
 * The app's memory of data loaded from the API (TanStack Query). It keeps
 * each loaded month, so moving between pages doesn't load it again, and
 * quietly reloads what's on screen when someone comes back to the tab.
 */
export function makeQueryClient({ retry = 2 }: { retry?: number | false } = {}): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Loaded check-ins count as fresh for 30 seconds; after that, coming
        // back to the page or tab reloads them, so other devices' changes appear
        staleTime: 30_000,
        // A brief network hiccup or server error is tried again before an error
        // shows. A refused request (signed out, no such route) isn't: it would
        // get the same answer, and the person would wait for nothing.
        retry: retry === false ? false : (failures, error) => failures < retry && isWorthRetrying(error),
      },
    },
  });
}

/** What the signed-in person's check-ins are remembered under, for one month or all of them */
export function checkInsKey(userId: string, month?: Month) {
  return month ? ["check-ins", userId, monthKey(month)] : ["check-ins", userId];
}

/**
 * What a whole year of the signed-in person's check-ins is remembered under
 * (for the month picker's numbers): "2026", beside months like "2026-11".
 */
export function yearKey(userId: string, year: number) {
  return ["check-ins", userId, String(year)];
}

/** Who is signed in, and how to get their Clerk token (from Clerk's useAuth) */
export type Auth = {
  userId: string | null | undefined;
  getToken: () => Promise<string | null>;
};

/** Clerk's short-lived token. Fails if the person's sign-in has ended meanwhile. */
export async function tokenFrom(auth: Auth): Promise<string> {
  const token = await auth.getToken();
  if (!token) throw new CheckInsError("signed-out", "Not signed in");
  return token;
}

/** How to load one month of the signed-in person's check-ins, and what to remember it as */
export function monthQuery(auth: Auth, month: Month) {
  return queryOptions({
    queryKey: checkInsKey(auth.userId ?? "", month),
    queryFn: async () => loadMonth(await tokenFrom(auth), month),
  });
}

/** How to load a whole year of the signed-in person's check-ins, and what to remember it as */
export function yearQuery(auth: Auth, year: number) {
  return queryOptions({
    queryKey: yearKey(auth.userId ?? "", year),
    queryFn: async () => loadYear(await tokenFrom(auth), year),
  });
}
