"use client";

import { useUser } from "@clerk/nextjs";
import { createContext, useContext, useEffect, useState } from "react";

import type { Problem } from "./problems";

/**
 * How long Clerk (our sign-in service) may take to start before people are
 * told something is wrong, in seconds. Every screen waits for it, so without
 * this they would see loading shapes forever.
 */
export const START_LIMIT_SECONDS = 8;

/** Why Embr couldn't start */
export type StartProblem = Extract<Problem, "storage-blocked" | "not-started">;

const StartProblemContext = createContext<StartProblem | null>(null);

/** What's stopping Embr from starting, or null while it's starting or has started */
export function useStartProblem(): StartProblem | null {
  return useContext(StartProblemContext);
}

/**
 * Watches whether Clerk starts. It sits around every screen, so moving to
 * another page doesn't start the wait again. If Clerk starts late after all,
 * the problem goes away by itself.
 */
export function StartProvider({ children }: { children: React.ReactNode }) {
  const { isLoaded } = useUser();
  const [problem, setProblem] = useState<StartProblem | null>(null);

  useEffect(() => {
    if (isLoaded) return;
    const timer = setTimeout(
      () => setProblem(storageIsBlocked() ? "storage-blocked" : "not-started"),
      START_LIMIT_SECONDS * 1000,
    );
    return () => {
      clearTimeout(timer);
      setProblem(null);
    };
  }, [isLoaded]);

  return <StartProblemContext value={isLoaded ? null : problem}>{children}</StartProblemContext>;
}

/**
 * Whether this browser refuses to let websites store data, which Clerk needs.
 * If not, we can't tell what went wrong: Clerk being down, the internet
 * dropping and a network blocking it all look the same from here.
 */
function storageIsBlocked(): boolean {
  try {
    localStorage.getItem("");
    return false;
  } catch {
    return true;
  }
}
