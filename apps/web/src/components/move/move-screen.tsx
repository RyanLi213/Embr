"use client";

import { useAuth } from "@clerk/nextjs";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, RotateCw } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { LoadFailed } from "@/components/check-in/load-failed";
import { CardOutline } from "@/components/loading/loading-outline";
import { Kicker } from "@/components/shell/page";
import { Button, buttonVariants } from "@/components/ui/button";
import { dayLabel } from "@/lib/calendar";
import type { CheckIn } from "@/lib/check-in";
import { answerLabel, QUESTIONS, summaryOf } from "@/lib/check-in-questions";
import { importCheckIns } from "@/lib/check-ins-api";
import { type Problem, problemOf, problemText } from "@/lib/problems";
import { checkInsKey, tokenFrom } from "@/lib/query-client";
import { reloadPage } from "@/lib/reload-page";
import { useStartProblem } from "@/lib/start-watch";
import { type CheckIns, deleteCheckIns } from "@/lib/store-load-check-in";
import { useAccount } from "@/lib/use-account";
import { useCheckInActions } from "@/lib/use-check-in-actions";
import { useBrowserCheckIns } from "@/lib/use-check-ins";

/** A day saved both in the account and in this browser, differently */
type Conflict = { date: string; account: CheckIn; browser: CheckIn };

type Phase =
  | { name: "waiting" }
  | { name: "moving" }
  | { name: "failed"; problem: Problem }
  | {
      name: "choosing";
      moved: number;
      /** Still to choose, most recent day first */
      conflicts: Conflict[];
      total: number;
      saving: boolean;
      /** What went wrong with the last save, if it failed */
      saveProblem: Problem | null;
    }
  | { name: "done"; moved: number };

const PAGE = "mx-auto max-w-[860px]";
const CARD =
  "rounded-[28px] border border-border bg-card px-[22px] py-7 shadow-[0_12px_35px_rgb(118_72_30/0.06)] md:px-12 md:py-11";
const HEADING = "mt-2 mb-2 text-[clamp(28px,4vw,40px)] leading-[1.1] font-extrabold tracking-[-0.03em] outline-none";
const TEXT = "text-base leading-[1.55] text-muted-foreground md:text-[17px]";

/**
 * The /move-check-ins page: moves check-ins saved in this browser (before
 * signing in) into the account. Days only in the browser move in. For a day
 * in both that differs, it shows the two side by side and asks which to keep.
 * Each day leaves the browser once it's settled, so stopping halfway is safe:
 * next time, only the unsettled days come back.
 */
export function MoveScreen() {
  const account = useAccount();
  const startProblem = useStartProblem();
  const browser = useBrowserCheckIns();
  const auth = useAuth();
  const client = useQueryClient();
  const { save } = useCheckInActions();
  const [phase, setPhase] = useState<Phase>({ name: "waiting" });
  // Moving starts once, even though React runs effects twice while developing
  const started = useRef(false);
  const signedIn = account.status === "signed-in";

  const move = useCallback(
    async (checkIns: CheckIns) => {
      setPhase({ name: "moving" });
      try {
        const sent = Object.values(checkIns);
        const result = await importCheckIns(await tokenFrom(auth), sent);
        const conflicts = result.conflicts
          .map((saved) => ({ date: saved.date, account: saved, browser: checkIns[saved.date] }))
          .sort((a, b) => b.date.localeCompare(a.date));

        // Every day that's settled leaves this browser: moved in, or already the same
        const unsettled = new Set(conflicts.map((conflict) => conflict.date));
        deleteCheckIns(sent.map((checkIn) => checkIn.date).filter((date) => !unsettled.has(date)));
        // The account changed, so screens load its months fresh
        void client.invalidateQueries({ queryKey: checkInsKey(auth.userId ?? "") });

        const moved = result.imported.length;
        setPhase(
          conflicts.length > 0
            ? { name: "choosing", moved, conflicts, total: conflicts.length, saving: false, saveProblem: null }
            : { name: "done", moved },
        );
      } catch (error) {
        setPhase({ name: "failed", problem: problemOf(error) });
      }
    },
    [auth, client],
  );

  useEffect(() => {
    if (!signedIn || !browser || Object.keys(browser).length === 0 || started.current) return;
    started.current = true;
    void move(browser);
  }, [signedIn, browser, move]);

  /** Keeps one version of the first day, or of every day left */
  async function keep(which: "account" | "browser", everyDay: boolean) {
    if (phase.name !== "choosing") return;
    const chosen = everyDay ? phase.conflicts : phase.conflicts.slice(0, 1);
    setPhase({ ...phase, saving: true, saveProblem: null });

    let settled = 0;
    try {
      for (const conflict of chosen) {
        if (which === "browser") await save(conflict.browser);
        deleteCheckIns([conflict.date]);
        settled += 1;
      }
      const left = phase.conflicts.slice(settled);
      setPhase(left.length > 0 ? { ...phase, conflicts: left, saving: false } : { name: "done", moved: phase.moved });
    } catch (error) {
      // The days already settled stay settled; the rest wait to try again
      setPhase({
        ...phase,
        conflicts: phase.conflicts.slice(settled),
        saving: false,
        saveProblem: problemOf(error),
      });
    }
  }

  if (account.status === "loading" && startProblem) {
    return <LoadFailed problem={startProblem} onRetry={reloadPage} className={PAGE} />;
  }
  if (account.status === "loading" || browser === null) return <CardOutline />;

  if (!signedIn) {
    return (
      <Message
        heading="Sign in to move your check-ins"
        text="Moving check-ins from this browser into an account needs you to be signed in."
        link={{ href: "/sign-in", label: "Sign in" }}
      />
    );
  }

  if (phase.name === "waiting" && Object.keys(browser).length === 0) {
    return (
      <Message
        heading="Nothing to move"
        text="There are no check-ins saved in this browser."
        link={{ href: "/", label: "Back to home" }}
      />
    );
  }

  if (phase.name === "waiting" || phase.name === "moving") {
    return (
      <div aria-busy className={PAGE}>
        <section className={CARD}>
          <h1 className={HEADING}>Moving your check-ins…</h1>
        </section>
      </div>
    );
  }

  if (phase.name === "failed") {
    return (
      <div className={PAGE}>
        <section role="alert" className={CARD}>
          <h1 className={HEADING}>Couldn’t move your check-ins</h1>
          <p className={TEXT}>{problemText(phase.problem, "move your check-ins")} They’re still saved in this browser.</p>
          <Button size="xl" className="mt-6" onClick={() => void move(browser)}>
            <RotateCw aria-hidden /> Try again
          </Button>
        </section>
      </div>
    );
  }

  if (phase.name === "done") {
    return (
      <Message
        kicker="All done"
        heading="Your check-ins are in your account"
        text={
          phase.moved > 0
            ? `Moved ${phase.moved === 1 ? "1 check-in" : `${phase.moved} check-ins`} from this browser. You’ll see them on every device where you sign in.`
            : "Your account already had these check-ins, so nothing needed to move."
        }
        link={{ href: "/calendar", label: "Go to calendar" }}
      />
    );
  }

  return <ChooseOne phase={phase} onKeep={(which, everyDay) => void keep(which, everyDay)} />;
}

/** One conflict: both versions side by side, and which to keep */
function ChooseOne({
  phase,
  onKeep,
}: {
  phase: Extract<Phase, { name: "choosing" }>;
  onKeep: (which: "account" | "browser", everyDay: boolean) => void;
}) {
  const [conflict] = phase.conflicts;
  const left = phase.conflicts.length;

  // Each new day's question is read out by screen readers
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, [conflict.date]);

  return (
    <div className={PAGE}>
      {phase.moved > 0 && (
        <p className="mb-4 rounded-2xl bg-[#eaf6ec] px-4 py-3 font-bold text-[#2f6a3a]">
          Moved {phase.moved === 1 ? "1 check-in" : `${phase.moved} check-ins`} into your account.
        </p>
      )}
      <section className={CARD}>
        <Kicker>
          Day {phase.total - left + 1} of {phase.total}
        </Kicker>
        <h1 ref={heading} tabIndex={-1} className={HEADING}>
          You have 2 saved check-ins for {dayLabel(conflict.date)}
        </h1>
        <p className={TEXT}>
          One is in your account. The other was saved in this browser before you signed in. Which one do
          you want to keep?
        </p>

        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <Version
            title="In your account"
            checkIn={conflict.account}
            disabled={phase.saving}
            onKeep={() => onKeep("account", false)}
          />
          <Version
            title="Saved in this browser"
            checkIn={conflict.browser}
            disabled={phase.saving}
            onKeep={() => onKeep("browser", false)}
          />
        </div>

        {phase.saveProblem && (
          <p role="alert" className="mt-5 rounded-2xl bg-[#fdeaed] px-4 py-3 font-bold text-destructive">
            Couldn’t save. {problemText(phase.saveProblem, "move your check-ins")}
          </p>
        )}

        {left >= 2 && (
          <div className="mt-7 border-t border-border pt-6">
            <p className="font-bold">Or choose for all {left} days at once:</p>
            <div className="mt-3 flex flex-col gap-2.5 md:flex-row">
              <Button variant="outline" size="xl" disabled={phase.saving} onClick={() => onKeep("account", true)}>
                Keep all from my account
              </Button>
              <Button variant="outline" size="xl" disabled={phase.saving} onClick={() => onKeep("browser", true)}>
                Use all from this browser
              </Button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

/** One version of a day's check-in, in words */
function Version({
  title,
  checkIn,
  disabled,
  onKeep,
}: {
  title: string;
  checkIn: CheckIn;
  disabled: boolean;
  onKeep: () => void;
}) {
  return (
    <article aria-label={title} className="flex flex-col rounded-2xl bg-muted p-5">
      <h2 className="text-lg font-extrabold">{title}</h2>
      <p className="mt-1 text-sm leading-[1.5] text-muted-foreground">{summaryOf(checkIn)}</p>
      <dl className="mt-4 flex-1 space-y-1.5">
        {QUESTIONS.map((question) => (
          <div key={question.key} className="flex justify-between gap-3">
            <dt className="text-muted-foreground">{question.title}</dt>
            <dd className="text-right font-extrabold">{answerLabel(question.key, checkIn[question.key])}</dd>
          </div>
        ))}
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">Flare day</dt>
          <dd className="font-extrabold">{checkIn.flare ? "Yes" : "No"}</dd>
        </div>
        {checkIn.note && (
          <div className="pt-1.5">
            <dt className="text-muted-foreground">Note</dt>
            <dd className="break-words italic">“{checkIn.note}”</dd>
          </div>
        )}
      </dl>
      <Button size="xl" className="mt-5" disabled={disabled} onClick={onKeep}>
        Keep this one
      </Button>
    </article>
  );
}

function Message({
  kicker,
  heading,
  text,
  link,
}: {
  kicker?: string;
  heading: string;
  text: string;
  link: { href: string; label: string };
}) {
  return (
    <div className={PAGE}>
      <section className={CARD}>
        {kicker && <Kicker>{kicker}</Kicker>}
        <h1 className={HEADING}>{heading}</h1>
        <p className={TEXT}>{text}</p>
        <Link href={link.href} className={buttonVariants({ size: "xl", className: "mt-6" })}>
          {link.label} <ArrowRight aria-hidden />
        </Link>
      </section>
    </div>
  );
}
