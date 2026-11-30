"use client";

import { Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { UNDO_SECONDS, useOfferUndo } from "@/components/undo/undo-provider";
import { dayLabel } from "@/lib/calendar";
import { type Problem, problemOf, problemText } from "@/lib/problems";
import type { CheckIn } from "@/lib/check-in";
import { useCheckInActions } from "@/lib/use-check-in-actions";
import { cn } from "@/lib/utils";

/**
 * "Delete this check-in": asks first, then deletes, then offers Undo for a
 * few seconds in case it was a mistake.
 */
export function DeleteCheckIn({
  checkIn,
  size = "xl",
  className,
  questionClassName,
}: {
  checkIn: CheckIn;
  /** The button's size, to match the buttons beside it */
  size?: "xl" | "2xl";
  /** For both the button and the "Delete...?" question that replaces it */
  className?: string;
  /** For the question only, for example to fill the rest of a row */
  questionClassName?: string;
}) {
  const [step, setStep] = useState<"idle" | "asking" | "deleting" | "failed">("idle");
  const [problem, setProblem] = useState<Problem>("server");
  const { remove, save } = useCheckInActions();
  const offerUndo = useOfferUndo();
  const questionId = useId();
  const cancel = useRef<HTMLButtonElement>(null);

  // When the question appears, put focus on its safe answer (Cancel)
  useEffect(() => {
    if (step === "asking") cancel.current?.focus();
  }, [step]);

  async function confirm() {
    setStep("deleting");
    try {
      await remove(checkIn.date);
      offerUndo({
        message: `Check-in for ${dayLabel(checkIn.date)} deleted.`,
        // Undo saves the very same check-in again
        undo: () => save(checkIn),
      });
    } catch (error) {
      setProblem(problemOf(error));
      setStep("failed");
    }
  }

  if (step === "idle") {
    return (
      <Button variant="destructive" size={size} className={className} onClick={() => setStep("asking")}>
        <Trash2 aria-hidden /> Delete this check-in
      </Button>
    );
  }

  return (
    <div
      role="group"
      aria-labelledby={questionId}
      className={cn("rounded-2xl bg-[#fdeaed] p-4", className, questionClassName)}
    >
      <p id={questionId} className="font-extrabold">
        Delete your check-in for {dayLabel(checkIn.date)}?
      </p>
      <p className="mt-1 text-sm text-muted-foreground">
        You can undo this for {UNDO_SECONDS} seconds afterwards.
      </p>
      {step === "failed" && (
        <p role="alert" className="mt-2 font-bold text-destructive">
          Couldn’t delete. {problemText(problem, "delete it")}
        </p>
      )}
      {/* Side by side when there's room, one under the other in a narrow space */}
      <div className="mt-4 flex flex-col gap-2.5 sm:flex-row sm:flex-wrap">
        <Button
          size="xl"
          // Solid red with white text: clear that this deletes, and readable on the pink box
          className="bg-destructive text-white shadow-none hover:bg-destructive/90"
          disabled={step === "deleting"}
          onClick={() => void confirm()}
        >
          {step === "deleting" ? "Deleting…" : "Yes, delete"}
        </Button>
        <Button ref={cancel} variant="outline" size="xl" onClick={() => setStep("idle")}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
