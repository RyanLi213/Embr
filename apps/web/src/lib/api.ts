import { createApiClient } from "@embr/api-client";

import { CheckInsError } from "./problems";

/** Where the API lives, set NEXT_PUBLIC_API_URL in production; defaults to your laptop*/
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** The one shared client the whole web app uses to talk to the API */
export const api = createApiClient(API_URL);

/**
 * Whether this page can reach the API: always when running on your laptop,
 * and online once NEXT_PUBLIC_API_URL points at the online API. (Until then,
 * the live site must not call "localhost": that's the visitor's own computer,
 * and browsers ask them for permission.)
 */
export function canReachApi(hostname = window.location.hostname): boolean {
  return Boolean(process.env.NEXT_PUBLIC_API_URL) || hostname === "localhost";
}

/**
 * Sends one request. No answer at all (no internet, or Embr can't be reached)
 * becomes an "unreachable" problem, so screens can say so.
 */
export async function send<T>(what: string, request: () => Promise<T>): Promise<T> {
  try {
    return await request();
  } catch {
    throw new CheckInsError("unreachable", `${what}: no answer from the API`);
  }
}

/** The API answered with an error: an expired sign-in (401), or anything else on our side */
export function refused(what: string, response: Response): CheckInsError {
  const problem = response.status === 401 ? "signed-out" : "server";
  return new CheckInsError(problem, `${what} failed (${response.status})`, response.status);
}

/** The request options that prove who is signed in, with Clerk's token */
export function signedIn(token: string) {
  return { headers: { Authorization: `Bearer ${token}` } };
}
