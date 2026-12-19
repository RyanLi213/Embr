import { useAuth } from "@clerk/nextjs";
import { queryOptions, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import type { AboutYou } from "./about-you";
import { deleteAboutYou, loadAboutYou, saveAboutYou } from "./about-you-api";
import { type Problem, problemOf } from "./problems";
import { type Auth, tokenFrom } from "./query-client";
import { useAccount } from "./use-account";
import { newsForYouKey } from "./use-news-for-you";

/** Where the "about you" answers are up to. `null` means nothing is saved yet. */
export type AboutYouState =
  | { status: "loading" }
  | { status: "failed"; problem: Problem; retry: () => void }
  | { status: "ready"; aboutYou: AboutYou | null };

/**
 * What the signed-in person's answers are remembered under. The person's own
 * ID is part of it, so someone signing in next on the same browser never gets
 * the last person's answers, even before the memory is emptied.
 */
export function aboutYouKey(userId: string) {
  return ["about-you", userId];
}

function aboutYouQuery(auth: Auth) {
  return queryOptions({
    queryKey: aboutYouKey(auth.userId ?? ""),
    queryFn: async () => loadAboutYou(await tokenFrom(auth)),
  });
}

/**
 * What the signed-in person has told Ask Embr, loaded from their account.
 * Guests can't save any, so a guest simply has none (and the API isn't asked).
 */
export function useAboutYou(): AboutYouState {
  const account = useAccount();
  const auth = useAuth();
  const signedIn = account.status === "signed-in";
  const loaded = useQuery({ ...aboutYouQuery(auth), enabled: signedIn });

  if (account.status === "loading") return { status: "loading" };
  if (!signedIn) return { status: "ready", aboutYou: null };
  if (loaded.isLoadingError) {
    return { status: "failed", problem: problemOf(loaded.error), retry: () => void loaded.refetch() };
  }
  if (loaded.data === undefined) return { status: "loading" };
  return { status: "ready", aboutYou: loaded.data };
}

/**
 * Saving and deleting the signed-in person's answers. Both throw a
 * `CheckInsError` if it didn't work, so the screen can say so and keep the picks.
 */
export function useAboutYouActions() {
  const { userId, getToken } = useAuth();
  const client = useQueryClient();

  /** Saves the answers, replacing any earlier ones */
  const save = useCallback(
    async (answers: AboutYou): Promise<void> => {
      const saved = await saveAboutYou(await tokenFrom({ userId, getToken }), answers);
      // Every screen showing them updates straight away, without loading again
      client.setQueryData<AboutYou | null>(aboutYouKey(userId ?? ""), saved);
      // The news picked for them depends on the answers, so it loads again
      void client.invalidateQueries({ queryKey: newsForYouKey(userId ?? "") });
    },
    [client, userId, getToken],
  );

  /** Deletes the answers */
  const remove = useCallback(async (): Promise<void> => {
    await deleteAboutYou(await tokenFrom({ userId, getToken }));
    client.setQueryData<AboutYou | null>(aboutYouKey(userId ?? ""), null);
    void client.invalidateQueries({ queryKey: newsForYouKey(userId ?? "") });
  }, [client, userId, getToken]);

  return { save, remove };
}
