"use client";

import { useEffect, useId, useRef, useState } from "react";

import { PickAny } from "@/components/account/pick-any";
import { ANSWER_BUTTON } from "@/components/check-in/answer-options";
import { Button } from "@/components/ui/button";
import { type Condition, CONDITIONS, type Joint, JOINTS, type Topic, TOPICS } from "@/lib/about-you";
import { rememberText } from "@/lib/chat";
import { type Problem, problemOf } from "@/lib/problems";
import { useAboutYouActions } from "@/lib/use-about-you";
import { cn } from "@/lib/utils";

import { EmbrSays } from "./embr-says";

type Step = "condition" | "joints" | "topics" | "confirm";

/** A tappable answer that moves straight on (so a plain button: radios would move on with the arrow keys) */
const MOVE_ON_BUTTON = cn(
  ANSWER_BUTTON,
  "aria-pressed:border-primary aria-pressed:bg-accent aria-pressed:text-primary focus-visible:outline-3 focus-visible:outline-offset-3 focus-visible:outline-ring/40",
);

const QUESTION = "text-lg font-extrabold outline-none";

/**
 * Ask Embr's three quick questions the first time someone opens it (which
 * arthritis, which joints, which topics), one at a time, then what it will
 * remember, to save or change. "Skip for now" saves nothing; it asks again
 * next visit.
 */
export function FirstVisit({ onDone }: { onDone: (how: "saved" | "skipped") => void }) {
  const [step, setStep] = useState<Step>("condition");
  const [condition, setCondition] = useState<Condition | undefined>();
  const [joints, setJoints] = useState<Joint[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { save } = useAboutYouActions();
  const questionId = useId();
  const question = useRef<HTMLParagraphElement>(null);
  // Counts the person's own steps, so focus follows them but isn't taken when the page opens
  const [moves, setMoves] = useState(0);

  useEffect(() => {
    if (moves > 0) question.current?.focus();
  }, [moves]);

  function go(next: Step) {
    setStep(next);
    setProblem(null);
    setMoves((count) => count + 1);
  }

  async function confirm() {
    if (!condition || saving) return;
    setSaving(true);
    setProblem(null);
    try {
      await save({ condition, joints, topics });
      onDone("saved");
    } catch (error) {
      // The picks stay, so trying again is one tap
      setProblem(problemOf(error));
      setSaving(false);
    }
  }

  return (
    <EmbrSays>
      {step === "condition" && (
        <div className="grid gap-4">
          <p>
            Hi! I’m Embr’s assistant. I answer questions about living with arthritis, using trusted health guides.
            Three quick questions first, so I can point you to what fits you.
          </p>
          <p id={questionId} ref={question} tabIndex={-1} className={QUESTION}>
            Which kind of arthritis do you have?
          </p>
          <div role="group" aria-labelledby={questionId} className="grid gap-2.5 sm:grid-cols-2">
            {CONDITIONS.map((choice) => (
              <button
                key={choice.value}
                type="button"
                aria-pressed={condition === choice.value}
                className={MOVE_ON_BUTTON}
                onClick={() => {
                  setCondition(choice.value);
                  go("joints");
                }}
              >
                {choice.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="justify-self-start rounded-md py-2 font-bold text-link underline underline-offset-4 hover:no-underline focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring/40"
            onClick={() => onDone("skipped")}
          >
            Skip for now
          </button>
        </div>
      )}

      {step === "joints" && (
        <div className="grid gap-4">
          <p id={questionId} ref={question} tabIndex={-1} className={QUESTION}>
            Which joints bother you most? Pick any.
          </p>
          <PickAny labelledBy={questionId} options={JOINTS} value={joints} onChange={setJoints} />
          <Button size="xl" className="justify-self-start" onClick={() => go("topics")}>
            Done
          </Button>
        </div>
      )}

      {step === "topics" && (
        <div className="grid gap-4">
          <p id={questionId} ref={question} tabIndex={-1} className={QUESTION}>
            What would you like to hear about? Pick any.
          </p>
          <PickAny labelledBy={questionId} options={TOPICS} value={topics} onChange={setTopics} />
          <Button size="xl" className="justify-self-start" onClick={() => go("confirm")}>
            Done
          </Button>
        </div>
      )}

      {step === "confirm" && condition && (
        <div className="grid gap-4">
          <p ref={question} tabIndex={-1} className={QUESTION}>
            {rememberText({ condition, joints, topics })}
          </p>
          {problem && (
            <p role="alert" className="font-bold text-destructive">
              {problem === "signed-out"
                ? "Your sign-in has expired. Sign in again to save this."
                : "Couldn’t save that. Please try again."}
            </p>
          )}
          <div className="flex flex-col gap-2.5 sm:flex-row">
            <Button size="xl" disabled={saving} onClick={() => void confirm()}>
              {saving ? "Saving…" : "Save"}
            </Button>
            <Button variant="outline" size="xl" disabled={saving} onClick={() => go("condition")}>
              Change
            </Button>
          </div>
        </div>
      )}
    </EmbrSays>
  );
}
