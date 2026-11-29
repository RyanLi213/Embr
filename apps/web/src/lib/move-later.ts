/**
 * Remembers that someone tapped "Not now" on "Move your check-ins into your
 * account?", until they next sign in. It's stored with Clerk's session ID,
 * and every sign-in gets a new one, so the next sign-in asks again.
 */

const KEY = "embr-move-later";

/** The sign-in session that said "Not now", if any */
export function movedLaterFor(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    // On the server, or a browser that blocks storage: nothing was said
    return null;
  }
}

export function moveLater(sessionId: string): void {
  try {
    localStorage.setItem(KEY, sessionId);
  } catch {
    // Can't remember it: the card simply asks again next time
  }
}
