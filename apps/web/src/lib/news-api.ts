import type { ApiNewsCard } from "@embr/api-client";

import { api, refused, send, signedIn } from "./api";

/**
 * The one place the website asks the API for the "New for you" news cards.
 * Screens go through `use-news-for-you.ts`.
 */

/** One news item picked for the person: its title, summary, address, site and day */
export type NewsPick = ApiNewsCard;

/** Up to 3 recent news items that fit the person's "about you" answers */
export async function loadNewsForYou(token: string): Promise<NewsPick[]> {
  const what = "Loading news for you";
  const { data, response } = await send(what, () => api.GET("/v1/news/for-you", signedIn(token)));
  if (!data) throw refused(what, response);
  return data;
}
