"use client";

import { X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { type Problem, problemOf, problemText } from "@/lib/problems";

/** How long the Undo button stays, in seconds */
export const UNDO_SECONDS = 10;

/** Something that can be undone, for example "Check-in for Thu, Nov 20 deleted." */
export type UndoOffer = {
  message: string;
  /** Puts things back the way they were. Throws if it couldn't. */
  undo: () => Promise<void>;
};

type Shown = UndoOffer & { state: "offered" | "undoing" | "failed" | "undone"; problem?: Problem };

const OfferUndo = createContext<(offer: UndoOffer) => void>(() => {});

/** Offers an Undo for a few seconds after a change, for example `offerUndo({ message, undo })` */
export function useOfferUndo() {
  return useContext(OfferUndo);
}

/**
 * The bar along the bottom of the screen that offers Undo after a check-in is
 * changed or deleted, in case someone really messed up.
 */
export function UndoProvider({ children }: { children: React.ReactNode }) {
  const [shown, setShown] = useState<Shown | null>(null);

  const offerUndo = useCallback((offer: UndoOffer) => setShown({ ...offer, state: "offered" }), []);

  // Goes away by itself: after the Undo time, or soon after "it's back"
  useEffect(() => {
    if (!shown || shown.state === "undoing") return;
    const seconds = shown.state === "undone" ? 4 : UNDO_SECONDS;
    const timer = setTimeout(() => setShown(null), seconds * 1000);
    return () => clearTimeout(timer);
  }, [shown]);

  async function undo() {
    if (!shown) return;
    setShown({ ...shown, state: "undoing" });
    try {
      await shown.undo();
      setShown({ ...shown, message: "Done, it’s back the way it was.", state: "undone" });
    } catch (error) {
      setShown({ ...shown, state: "failed", problem: problemOf(error) });
    }
  }

  return (
    <OfferUndo value={offerUndo}>
      {children}
      {/* Always on the page, so screen readers announce what appears in it */}
      <div
        role="status"
        className="pointer-events-none fixed inset-x-0 bottom-[88px] z-50 flex justify-center px-4 md:bottom-6 md:left-[210px] lg:left-[248px]"
      >
        {shown && (
          <div className="pointer-events-auto flex max-w-[560px] items-center gap-3 rounded-2xl bg-foreground px-4 py-3 text-background shadow-lg">
            <p className="flex-1 font-bold">
              {shown.state === "failed"
                ? `Couldn’t undo. ${problemText(shown.problem ?? "server", "undo this")}`
                : shown.message}
            </p>
            {shown.state !== "undone" && (
              <Button
                variant="outline"
                size="xl"
                disabled={shown.state === "undoing"}
                onClick={() => void undo()}
                className="bg-background text-foreground"
              >
                {shown.state === "undoing" ? "Undoing…" : "Undo"}
              </Button>
            )}
            <button
              type="button"
              aria-label="Close"
              onClick={() => setShown(null)}
              className="grid size-12 shrink-0 place-items-center rounded-full hover:bg-white/10"
            >
              <X aria-hidden className="size-5" />
            </button>
          </div>
        )}
      </div>
    </OfferUndo>
  );
}
