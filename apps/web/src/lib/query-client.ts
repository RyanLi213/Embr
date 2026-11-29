import { QueryClient, queryOptions } from "@tanstack/react-query";

import { type Month, monthKey } from "./calendar";
import { loadMonth } from "./check-ins-api";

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
        // A brief network hiccup is tried again before an error shows
        retry,
      },
    },
  });
}

/** What the signed-in person's check-ins are remembered under, for one month or all of them */
export function checkInsKey(userId: string, month?: Month) {
  return month ? ["check-ins", userId, monthKey(month)] : ["check-ins", userId];
}

/** Who is signed in, and how to get their Clerk token (from Clerk's useAuth) */
export type Auth = {
  userId: string | null | undefined;
  getToken: () => Promise<string | null>;
};

/** Clerk's short-lived token. Fails if the person has signed out meanwhile. */
export async function tokenFrom(auth: Auth): Promise<string> {
  const token = await auth.getToken();
  if (!token) throw new Error("Not signed in");
  return token;
}

/** How to load one month of the signed-in person's check-ins, and what to remember it as */
export function monthQuery(auth: Auth, month: Month) {
  return queryOptions({
    queryKey: checkInsKey(auth.userId ?? "", month),
    queryFn: async () => loadMonth(await tokenFrom(auth), month),
  });
}
