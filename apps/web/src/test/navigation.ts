/**
 * Stands in for Next.js's `next/navigation` in tests that read the page's
 * address. Use it with:
 *
 *   vi.mock("next/navigation", () => import("@/test/navigation"));
 *
 * Like the real one, `useSearchParams` follows the address when the page
 * changes it with `window.history.replaceState`.
 */
import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Tell every reader when the test browser's address is replaced, as Next.js does
const replaceState = window.history.replaceState.bind(window.history);
window.history.replaceState = (...args: Parameters<History["replaceState"]>) => {
  replaceState(...args);
  listeners.forEach((listener) => listener());
};

/** The part of the address after "?", as `URLSearchParams` */
export function useSearchParams(): URLSearchParams {
  const search = useSyncExternalStore(
    subscribe,
    () => window.location.search,
    () => "",
  );
  return new URLSearchParams(search);
}

/** Puts the test browser on an address, for example "/calendar?month=2026-03" */
export function visit(address: string) {
  window.history.replaceState(null, "", address);
}

/** The test browser's address now, for example "/calendar?month=2026-03" */
export function currentAddress(): string {
  return window.location.pathname + window.location.search;
}
