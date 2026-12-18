import type { ApiAboutYou } from "@embr/api-client";

import { type AboutYou, aboutYouSchema } from "./about-you";
import { api, refused, send, signedIn } from "./api";

/**
 * The one place the website talks to the API about what someone has told Ask
 * Embr. Every call proves who is signed in with Clerk's token; screens go
 * through `use-about-you.ts`.
 */

/** The website's shape. The API's extra details (like when they were saved) are left out. */
function fromApi(saved: ApiAboutYou): AboutYou {
  return aboutYouSchema.parse(saved);
}

/** The person's saved answers, or null if they haven't saved any */
export async function loadAboutYou(token: string): Promise<AboutYou | null> {
  const what = "Loading what Ask Embr knows";
  const { data, response } = await send(what, () => api.GET("/v1/me/about-you", signedIn(token)));
  if (!response.ok) throw refused(what, response);
  return data ? fromApi(data) : null;
}

/** Saves the person's answers, replacing any earlier ones, and gives back what was saved */
export async function saveAboutYou(token: string, answers: AboutYou): Promise<AboutYou> {
  const what = "Saving what Ask Embr knows";
  const { data, response } = await send(what, () =>
    api.PUT("/v1/me/about-you", { body: answers, ...signedIn(token) }),
  );
  if (!data) throw refused(what, response);
  return fromApi(data);
}

/** Deletes the person's answers. Deleting answers already gone is fine. */
export async function deleteAboutYou(token: string): Promise<void> {
  const what = "Deleting what Ask Embr knows";
  const { response } = await send(what, () => api.DELETE("/v1/me/about-you", signedIn(token)));
  if (!response.ok) throw refused(what, response);
}
