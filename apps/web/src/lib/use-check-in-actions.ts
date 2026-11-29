import { useAuth } from "@clerk/nextjs";
import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { monthOfDay } from "./calendar";
import type { CheckIn } from "./check-in";
import { deleteDay, saveDay } from "./check-ins-api";
import { CheckInsError } from "./problems";
import { checkInsKey, tokenFrom } from "./query-client";
import { type CheckIns, deleteCheckIns, saveCheckIn } from "./store-load-check-in";
import { useAccount } from "./use-account";

/** A guest's change, in this browser. A browser that won't save becomes a "browser" problem. */
function inBrowser(change: () => void): void {
  try {
    change();
  } catch (error) {
    throw new CheckInsError("browser", `This browser didn't save the change (${String(error)})`);
  }
}

/**
 * Saving and deleting check-ins, wherever they live: a guest's in this
 * browser, a signed-in person's in their account. Both throw if it didn't
 * work, so the screen can say so and keep the person's answers.
 */
export function useCheckInActions() {
  const signedIn = useAccount().status === "signed-in";
  const { userId, getToken } = useAuth();
  const client = useQueryClient();

  /** Changes the remembered month this day is in, if it has been loaded */
  const updateMonth = useCallback(
    (date: string, change: (month: CheckIns) => CheckIns) => {
      client.setQueryData<CheckIns>(checkInsKey(userId ?? "", monthOfDay(date)), (month) =>
        // A month that hasn't been loaded yet is simply loaded fresh later
        month ? change(month) : month,
      );
    },
    [client, userId],
  );

  /** Saves a day's check-in, replacing any earlier one */
  const save = useCallback(
    async (checkIn: CheckIn): Promise<void> => {
      if (!signedIn) return inBrowser(() => saveCheckIn(checkIn));
      const saved = await saveDay(await tokenFrom({ userId, getToken }), checkIn);
      // Every screen showing this month updates straight away, without reloading
      updateMonth(saved.date, (month) => ({ ...month, [saved.date]: saved }));
    },
    [signedIn, userId, getToken, updateMonth],
  );

  /** Deletes a day's check-in */
  const remove = useCallback(
    async (date: string): Promise<void> => {
      if (!signedIn) return inBrowser(() => deleteCheckIns([date]));
      await deleteDay(await tokenFrom({ userId, getToken }), date);
      updateMonth(date, (month) => {
        const left = { ...month };
        delete left[date];
        return left;
      });
    },
    [signedIn, userId, getToken, updateMonth],
  );

  return { save, remove };
}
