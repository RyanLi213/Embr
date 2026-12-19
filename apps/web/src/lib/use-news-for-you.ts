import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";

import { loadNewsForYou, type NewsPick } from "./news-api";
import { tokenFrom } from "./query-client";

/** Where the "New for you" picks are up to. A failure shows nothing, so it needs no details. */
export type NewsForYouState =
  | { status: "loading" }
  | { status: "failed" }
  | { status: "ready"; picks: NewsPick[] };

/** What the signed-in person's picks are remembered under, with their own ID in it */
export function newsForYouKey(userId: string) {
  return ["news-for-you", userId];
}

/** The news picked for the signed-in person (Ask Embr is only for signed-in people) */
export function useNewsForYou(): NewsForYouState {
  const auth = useAuth();
  const loaded = useQuery({
    queryKey: newsForYouKey(auth.userId ?? ""),
    queryFn: async () => loadNewsForYou(await tokenFrom(auth)),
    enabled: Boolean(auth.userId),
  });

  if (loaded.isError) return { status: "failed" };
  if (loaded.data === undefined) return { status: "loading" };
  return { status: "ready", picks: loaded.data };
}
