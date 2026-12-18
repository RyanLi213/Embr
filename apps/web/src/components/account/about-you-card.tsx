"use client";

import { Pencil, Plus, RotateCw, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { AnswerOptions } from "@/components/check-in/answer-options";
import { Bar, LoadingOutline } from "@/components/loading/loading-outline";
import { Button } from "@/components/ui/button";
import {
  type AboutYou,
  type Condition,
  CONDITIONS,
  conditionLabel,
  type Joint,
  JOINTS,
  labelsOf,
  type Topic,
  TOPICS,
} from "@/lib/about-you";
import { type Problem, problemOf } from "@/lib/problems";
import { useAboutYou, useAboutYouActions } from "@/lib/use-about-you";
import { cn } from "@/lib/utils";

import { PickAny } from "./pick-any";

const TITLE = "What Ask Embr knows about you";

/** What went wrong, in this card's words. `doing` finishes "Sign in again to … this." */
function problemSentence(problem: Problem, doing: "see" | "save" | "delete"): string {
  if (problem === "signed-out") return `Your sign-in has expired. Sign in again to ${doing} this.`;
  if (doing === "see") return "Couldn’t load this. Please try again.";
  return `Couldn’t ${doing} that. Please try again.`;
}

/**
 * The Profile's card showing what the signed-in person has told Ask Embr about
 * themselves (their kind of arthritis, joints and topics), where they can add,
 * change or delete it.
 */
export function AboutYouCard({ className }: { className?: string }) {
  const state = useAboutYou();
  const [mode, setMode] = useState<"view" | "editing">("view");
  const [notice, setNotice] = useState<"Saved." | "Deleted." | null>(null);
  const titleId = useId();
  const title = useRef<HTMLHeadingElement>(null);
  // Set when the person's own action swaps what's in the card, so focus isn't lost
  const [focusTitle, setFocusTitle] = useState(0);

  useEffect(() => {
    if (focusTitle > 0) title.current?.focus();
  }, [focusTitle]);

  function show(nextMode: "view" | "editing", nextNotice: typeof notice = null) {
    setMode(nextMode);
    setNotice(nextNotice);
    setFocusTitle((count) => count + 1);
  }

  return (
    <section
      aria-labelledby={titleId}
      className={cn(
        "w-full rounded-[28px] border border-border bg-card px-[22px] py-7 shadow-[0_12px_35px_rgb(118_72_30/0.06)] md:px-11 md:py-9",
        className,
      )}
    >
      <h2
        id={titleId}
        ref={title}
        tabIndex={-1}
        className="text-[22px] leading-tight font-extrabold tracking-[-0.02em] outline-none"
      >
        {TITLE}
      </h2>

      {state.status === "loading" && (
        <LoadingOutline label="Loading what Ask Embr knows about you" className="mt-5 grid gap-3">
          <Bar className="h-[68px] rounded-2xl" />
          <Bar className="h-[68px] rounded-2xl" />
          <Bar className="h-14 w-40 rounded-lg" />
        </LoadingOutline>
      )}

      {state.status === "failed" && (
        <div role="alert" className="mt-3">
          <p className="text-muted-foreground">{problemSentence(state.problem, "see")}</p>
          {state.problem !== "signed-out" && (
            <Button variant="outline" size="xl" className="mt-4" onClick={state.retry}>
              <RotateCw aria-hidden /> Try again
            </Button>
          )}
        </div>
      )}

      {state.status === "ready" && mode === "editing" && (
        <AboutYouQuestions
          saved={state.aboutYou}
          onSaved={() => show("view", "Saved.")}
          onCancel={() => show("view")}
        />
      )}

      {state.status === "ready" && mode === "view" && (
        <>
          {notice && (
            <p role="status" className="mt-2 font-bold">
              {notice}
            </p>
          )}
          {state.aboutYou ? (
            <SavedAnswers
              aboutYou={state.aboutYou}
              onChange={() => show("editing")}
              onAsking={() => setNotice(null)}
              onDeleted={() => show("view", "Deleted.")}
            />
          ) : (
            <>
              <p className="mt-3 leading-[1.6] text-muted-foreground">
                Nothing saved yet. Tell Ask Embr a little about your arthritis, so it can point you to what fits
                you.
              </p>
              <Button size="xl" className="mt-5" onClick={() => show("editing")}>
                <Plus aria-hidden /> Add
              </Button>
            </>
          )}
        </>
      )}
    </section>
  );
}

/** The saved answers, with Change and Delete (which asks first) */
function SavedAnswers({
  aboutYou,
  onChange,
  onAsking,
  onDeleted,
}: {
  aboutYou: AboutYou;
  onChange: () => void;
  /** Delete was tapped: anything said about the last action no longer applies */
  onAsking: () => void;
  onDeleted: () => void;
}) {
  const [step, setStep] = useState<"idle" | "asking" | "deleting">("idle");
  const [problem, setProblem] = useState<Problem | null>(null);
  const { remove } = useAboutYouActions();
  const questionId = useId();
  const cancel = useRef<HTMLButtonElement>(null);

  // When the question appears, put focus on its safe answer (Cancel)
  useEffect(() => {
    if (step === "asking" && !problem) cancel.current?.focus();
  }, [step, problem]);

  async function confirm() {
    setStep("deleting");
    setProblem(null);
    try {
      await remove();
      onDeleted();
    } catch (error) {
      setProblem(problemOf(error));
      setStep("asking");
    }
  }

  const listed = (labels: string[]) => (labels.length > 0 ? labels.join(", ") : "None picked");

  return (
    <>
      <dl className="mt-5 grid gap-3">
        <Row label="Arthritis" value={conditionLabel(aboutYou.condition, { onCard: true })} />
        <Row label="Joints" value={listed(labelsOf(aboutYou.joints, JOINTS))} />
        <Row label="Topics" value={listed(labelsOf(aboutYou.topics, TOPICS))} />
      </dl>

      {step === "idle" ? (
        <div className="mt-5 flex flex-col gap-2.5 sm:flex-row">
          <Button variant="outline" size="xl" onClick={onChange}>
            <Pencil aria-hidden /> Change
          </Button>
          <Button
            variant="destructive"
            size="xl"
            onClick={() => {
              onAsking();
              setStep("asking");
            }}
          >
            <Trash2 aria-hidden /> Delete
          </Button>
        </div>
      ) : (
        <div role="group" aria-labelledby={questionId} className="mt-5 rounded-2xl bg-[#fdeaed] p-4">
          <p id={questionId} className="font-extrabold">
            Delete what Ask Embr knows about you?
          </p>
          <p className="mt-1 text-sm text-muted-foreground">It will ask again next time.</p>
          {problem && (
            <p role="alert" className="mt-2 font-bold text-destructive">
              {problemSentence(problem, "delete")}
            </p>
          )}
          <div className="mt-4 flex flex-col gap-2.5 sm:flex-row">
            <Button
              size="xl"
              // Solid red with white text: clear that this deletes, and readable on the pink box
              className="bg-destructive text-white shadow-none hover:bg-destructive/90"
              disabled={step === "deleting"}
              onClick={() => void confirm()}
            >
              {step === "deleting" ? "Deleting…" : "Delete"}
            </Button>
            <Button
              ref={cancel}
              variant="outline"
              size="xl"
              onClick={() => {
                setProblem(null);
                setStep("idle");
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}
    </>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-muted px-4 py-3">
      <dt className="text-sm font-bold text-muted-foreground">{label}</dt>
      <dd className="text-lg font-extrabold break-words">{value}</dd>
    </div>
  );
}

/** The three questions, starting with the saved answers picked (if any) */
function AboutYouQuestions({
  saved,
  onSaved,
  onCancel,
}: {
  saved: AboutYou | null;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [condition, setCondition] = useState<Condition | undefined>(saved?.condition);
  const [joints, setJoints] = useState<Joint[]>(saved?.joints ?? []);
  const [topics, setTopics] = useState<Topic[]>(saved?.topics ?? []);
  const [saving, setSaving] = useState(false);
  const [needsCondition, setNeedsCondition] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { save } = useAboutYouActions();
  const ids = { condition: useId(), joints: useId(), topics: useId() };

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (saving) return;
    if (!condition) {
      setNeedsCondition(true);
      return;
    }
    setSaving(true);
    setProblem(null);
    try {
      await save({ condition, joints, topics });
      onSaved();
    } catch (error) {
      // The picks stay as they are, so trying again is one tap
      setProblem(problemOf(error));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="mt-5 grid gap-7">
      <div className="grid gap-3">
        <h3 id={ids.condition} className="text-lg font-extrabold">
          Which kind of arthritis do you have?
        </h3>
        <AnswerOptions
          name="condition"
          labelledBy={ids.condition}
          options={CONDITIONS}
          value={condition}
          onChange={(picked) => {
            setCondition(picked);
            setNeedsCondition(false);
          }}
          layout="grid"
        />
        {needsCondition && (
          <p role="alert" className="font-bold text-destructive">
            Pick which kind of arthritis you have first.
          </p>
        )}
      </div>

      <div className="grid gap-3">
        <h3 id={ids.joints} className="text-lg font-extrabold">
          Which joints bother you most? Pick any.
        </h3>
        <PickAny labelledBy={ids.joints} options={JOINTS} value={joints} onChange={setJoints} />
      </div>

      <div className="grid gap-3">
        <h3 id={ids.topics} className="text-lg font-extrabold">
          What would you like to hear about? Pick any.
        </h3>
        <PickAny labelledBy={ids.topics} options={TOPICS} value={topics} onChange={setTopics} />
      </div>

      <div>
        {problem && (
          <p role="alert" className="mb-3 font-bold text-destructive">
            {problemSentence(problem, "save")}
          </p>
        )}
        <div className="flex flex-col gap-2.5 sm:flex-row">
          <Button type="submit" size="xl" disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </Button>
          <Button type="button" variant="outline" size="xl" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </div>
    </form>
  );
}
