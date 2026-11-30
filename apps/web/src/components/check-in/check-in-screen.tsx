"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Mascot } from "@/components/brand/mascot";
import { CardOutline } from "@/components/loading/loading-outline";
import { Kicker } from "@/components/shell/page";
import { buttonVariants } from "@/components/ui/button";
import { useOfferUndo } from "@/components/undo/undo-provider";
import {
  calendarHref,
  canStillCheckIn,
  checkInDayFrom,
  dayLabel,
  MISSED_DAY_LIMIT,
  monthOfDay,
} from "@/lib/calendar";
import { toDateKey } from "@/lib/today";
import { useCheckInActions } from "@/lib/use-check-in-actions";
import { useCheckIns } from "@/lib/use-check-ins";
import { useCurrentHour } from "@/lib/use-current-hour";

import { BackLink } from "./back-link";
import { CheckInFlow } from "./check-in-flow";
import { LoadFailed } from "./load-failed";
import { TodaySummary } from "./today-summary";

type CheckInScreenProps = {
  /** The day asked for in the address (`?date=YYYY-MM-DD`); today if missing */
  requestedDate?: string;
  /** Open straight into changing the answers (`&change=1`, from the calendar) */
  startChanging?: boolean;
};

/**
 * The /check-in page: the day's answers if there are some, otherwise the
 * check-in itself, and a thank-you once it is saved. Usually for today; the
 * calendar opens it for a past day too.
 */
export function CheckInScreen({ requestedDate, startChanging = false }: CheckInScreenProps) {
  const hour = useCurrentHour();
  const today = hour === null ? null : toDateKey(hour);
  const date = today === null ? null : checkInDayFrom(requestedDate, today);
  const state = useCheckIns(date ? [monthOfDay(date)] : []);
  const [view, setView] = useState<"start" | "changing" | "done">(startChanging ? "changing" : "start");
  const offerUndo = useOfferUndo();
  const { save } = useCheckInActions();

  // Next.js keeps a page's state while you visit other pages, and shows it
  // again when you come back. Start over on each visit instead, so a finished
  // check-in shows the day's answers next time, not the thank-you again.
  // (An unfinished check-in still picks up where it was left.)
  useEffect(() => () => setView("start"), []);

  // The day and its check-ins are only known in the browser
  if (date === null || today === null || state.status === "loading") {
    return <CardOutline />;
  }
  if (state.status === "failed") {
    return <LoadFailed problem={state.problem} onRetry={state.retry} className="mx-auto max-w-[860px]" />;
  }

  const isPast = date < today;
  const saved = state.checkIns[date];

  if (view === "done") return <CheckInDone date={date} isPast={isPast} />;
  if (saved && view === "start") {
    return (
      <TodaySummary checkIn={saved} isToday={!isPast} onChangeAnswers={() => setView("changing")} />
    );
  }
  if (!saved && !canStillCheckIn(date, today)) return <TooLongAgo date={date} />;

  return (
    <CheckInFlow
      date={date}
      isPast={isPast}
      initial={view === "changing" ? saved : undefined}
      onSaved={() => {
        // Changing answers can be undone, in case someone really messed up
        if (view === "changing" && saved) {
          offerUndo({
            message: `Check-in for ${dayLabel(date)} updated.`,
            undo: () => save(saved),
          });
        }
        setView("done");
      }}
      onExit={view === "changing" ? () => setView("start") : undefined}
    />
  );
}

/** The thank-you after finishing a check-in. */
function CheckInDone({ date, isPast }: { date: string; isPast: boolean }) {
  // Move focus here, so screen readers announce that the check-in is saved
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);

  // A past day was opened from the calendar, so that's where to go back to, on its month
  const back = isPast
    ? { href: calendarHref(monthOfDay(date)), label: "Back to calendar" }
    : { href: "/", label: "Back to home" };

  return (
    <div className="mx-auto max-w-[860px]">
      <BackLink href={back.href} />
      <div className="mx-auto max-w-[620px] py-6 text-center md:py-10">
        <Mascot height={150} preload className="mx-auto h-[130px] w-auto md:h-[150px]" />
        <Kicker className="mt-4">Check-in complete</Kicker>
        <h1
          ref={heading}
          tabIndex={-1}
          className="my-2.5 text-[clamp(32px,5vw,46px)] leading-[1.08] font-extrabold tracking-[-0.04em] outline-none"
        >
          You did something kind for yourself.
        </h1>
        <p className="mx-auto mb-6 text-lg leading-[1.55] text-muted-foreground">
          Thanks for checking in. I’ll keep this here so you can notice what helps over time.
        </p>
        <Link href={back.href} className={buttonVariants({ size: "2xl" })}>
          {back.label} <ArrowRight aria-hidden />
        </Link>
      </div>
    </div>
  );
}

/** A day with no check-in, too long ago to add one now. */
function TooLongAgo({ date }: { date: string }) {
  // Back to the calendar, on this day's month
  const calendar = calendarHref(monthOfDay(date));

  return (
    <div className="mx-auto max-w-[860px]">
      <BackLink href={calendar} />
      <section className="mt-5 rounded-[28px] border border-border bg-card px-[22px] py-7 md:px-12 md:py-11">
        <Kicker>{dayLabel(date)}</Kicker>
        <h1 className="mt-2 mb-2 text-[clamp(28px,4vw,40px)] leading-[1.1] font-extrabold tracking-[-0.03em]">
          This day is too long ago to check in
        </h1>
        <p className="text-base leading-[1.55] text-muted-foreground md:text-[17px]">
          You can check in for today, or for any of the last {MISSED_DAY_LIMIT} days you missed.
        </p>
        <Link href={calendar} className={buttonVariants({ size: "xl", className: "mt-6" })}>
          Back to calendar <ArrowRight aria-hidden />
        </Link>
      </section>
    </div>
  );
}
