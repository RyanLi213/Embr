"use client";

import { ArrowRight, NotebookPen, Pencil } from "lucide-react";
import Link from "next/link";

import { Mascot } from "@/components/brand/mascot";
import { DeleteCheckIn } from "@/components/check-in/delete-check-in";
import { Kicker } from "@/components/shell/page";
import { buttonVariants } from "@/components/ui/button";
import { canStillCheckIn, dayLabel, MISSED_DAY_LIMIT } from "@/lib/calendar";
import { type CheckIn, type DayColour, dayColour } from "@/lib/check-in";
import { answerLabel, QUESTIONS, summaryOf } from "@/lib/check-in-questions";

const HEADINGS: Record<DayColour, string> = {
  good: "A good day",
  okay: "An okay day",
  hard: "A harder day",
  flare: "A flare day",
};

// How full each answer's bar is: answer 1 is a fifth, answer 5 is full
const BAR_WIDTHS = ["w-1/5", "w-2/5", "w-3/5", "w-4/5", "w-full"];

type DayDetailsProps = {
  /** The day to show, or null before one is picked */
  date: string | null;
  /** Today as YYYY-MM-DD */
  today: string;
  checkIn: CheckIn | undefined;
  ref?: React.Ref<HTMLElement>;
};

/** The panel beside the calendar: how the picked day went. */
export function DayDetails({ date, today, checkIn, ref }: DayDetailsProps) {
  const isToday = date === today;

  let kicker = "";
  let heading = "Pick a day";
  if (date) {
    kicker = isToday ? `Today, ${dayLabel(date)}` : dayLabel(date);
    if (checkIn) heading = HEADINGS[dayColour(checkIn)];
    else heading = isToday ? "No check-in yet" : "No check-in";
  }

  return (
    <section
      ref={ref}
      aria-labelledby="day-heading"
      // Scroll margins keep it clear of the phone's bottom menu when scrolled to
      className="scroll-mt-4 scroll-mb-[92px] rounded-[22px] border border-border bg-card px-[22px] py-7 shadow-[0_6px_20px_rgb(55_36_21/0.035)] md:scroll-mb-4 md:px-[27px] md:py-[30px]"
    >
      {/* Read out again when another day is picked */}
      <div aria-live="polite">
        {kicker && <Kicker>{kicker}</Kicker>}
        <h2 id="day-heading" className="mt-1.5 text-[27px] leading-[1.15] font-extrabold tracking-[-0.02em]">
          {heading}
        </h2>
      </div>

      {!date && (
        <p className="mt-3 leading-[1.5] text-muted-foreground">
          Tap a day on the calendar to see how it felt.
        </p>
      )}
      {date && checkIn && <CheckInDetails checkIn={checkIn} />}
      {date && !checkIn && <NoCheckIn date={date} today={today} />}
    </section>
  );
}

function CheckInDetails({ checkIn }: { checkIn: CheckIn }) {
  return (
    <>
      <p className="mt-2 leading-[1.5] text-muted-foreground">{summaryOf(checkIn)}</p>

      <dl className="mt-6 space-y-5">
        {QUESTIONS.map((question) => (
          // The bar sits along the bottom of each row, so leave room for it
          <div key={question.key} className="relative flex justify-between gap-3 pb-4">
            <dt className="text-muted-foreground">{question.title}</dt>
            <dd className="text-right font-extrabold">
              {answerLabel(question.key, checkIn[question.key])}
              <span
                aria-hidden
                className="absolute inset-x-0 bottom-0 h-[7px] overflow-hidden rounded-[5px] bg-[#f0e7dc]"
              >
                <span
                  className={`block h-full rounded-[5px] bg-[#ff7a95] ${BAR_WIDTHS[checkIn[question.key] - 1]}`}
                />
              </span>
            </dd>
          </div>
        ))}
      </dl>

      {checkIn.note && (
        <div className="mt-7 flex gap-2.5 rounded-[14px] bg-[#fff7e8] p-[17px] text-[#78604f]">
          <NotebookPen aria-hidden className="size-[19px] shrink-0" />
          <p className="text-sm leading-[1.5] break-words italic">
            <span className="sr-only">Note: </span>“{checkIn.note}”
          </p>
        </div>
      )}

      {/* Any day's answers can be changed, or the check-in deleted */}
      <Link
        href={`/check-in?date=${checkIn.date}&change=1`}
        className={buttonVariants({ variant: "outline", size: "xl", className: "mt-7 w-full" })}
      >
        <Pencil aria-hidden /> Change answers
      </Link>
      <DeleteCheckIn checkIn={checkIn} className="mt-3 w-full" />
    </>
  );
}

function NoCheckIn({ date, today }: { date: string; today: string }) {
  const isToday = date === today;
  const missed = date < today && canStillCheckIn(date, today);
  const tooLongAgo = date < today && !missed;

  return (
    <div className="mt-8 text-center">
      <Mascot height={90} className="mx-auto h-[90px] w-auto" />
      <p className="mt-3 text-muted-foreground">
        {isToday && "You haven’t checked in today yet."}
        {missed && `Missed this day? You can still check in for any of the last ${MISSED_DAY_LIMIT} days.`}
        {tooLongAgo && `There isn’t a check-in for this day. You can only check in for the last ${MISSED_DAY_LIMIT} days.`}
        {date > today && "There isn’t a check-in for this day."}
      </p>
      {isToday && (
        <Link href="/check-in" className={buttonVariants({ size: "xl", className: "mt-5" })}>
          Check in now <ArrowRight aria-hidden />
        </Link>
      )}
      {missed && (
        <Link
          href={`/check-in?date=${date}`}
          // Short enough for one line in the narrowest card (the day is named
          // above it), but very large text can still take two
          className={buttonVariants({ size: "xl", className: "mt-5 h-auto min-h-14 py-3 whitespace-normal" })}
        >
          Check in for this day
        </Link>
      )}
    </div>
  );
}
