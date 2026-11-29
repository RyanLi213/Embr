/**
 * What can go wrong when loading or saving check-ins, in the person's terms,
 * and the words every screen shows for each. One place, so the same problem
 * always reads the same way.
 */

/**
 * - `unreachable`: no answer at all (no internet, or Embr can't be reached)
 * - `server`: Embr answered, but with an error
 * - `signed-out`: the person's sign-in has expired
 * - `browser`: this browser wouldn't save a guest's change
 */
export type Problem = "unreachable" | "server" | "signed-out" | "browser";

/** Loading or saving check-ins didn't work. `problem` says why, for the screen. */
export class CheckInsError extends Error {
  readonly problem: Problem;
  /** The API's answer code, when it answered */
  readonly status: number | undefined;

  constructor(problem: Problem, message: string, status?: number) {
    super(message);
    this.name = "CheckInsError";
    this.problem = problem;
    this.status = status;
  }
}

/** What went wrong. Anything unexpected (like a reply in the wrong shape) is on our side. */
export function problemOf(error: unknown): Problem {
  return error instanceof CheckInsError ? error.problem : "server";
}

/**
 * Whether trying again by itself might work: when there was no answer, or the
 * server erred. Not when the request itself was refused (signed out, no such
 * route), since asking again gets the same answer.
 */
export function isWorthRetrying(error: unknown): boolean {
  return error instanceof CheckInsError && (error.problem === "unreachable" || (error.status ?? 0) >= 500);
}

/**
 * The sentences that say what went wrong and what to do about it.
 * `signInTo` finishes "Sign in again to …", for example "see your check-ins".
 */
export function problemText(problem: Problem, signInTo: string): string {
  switch (problem) {
    case "unreachable":
      return "Couldn’t reach Embr. Check your internet connection, then try again.";
    case "server":
      return "Something went wrong on our side. Try again in a moment.";
    case "signed-out":
      return `Your sign-in has expired. Sign in again to ${signInTo}.`;
    case "browser":
      return "This browser didn’t let Embr save the change. Check that it lets websites save data, then try again.";
  }
}
