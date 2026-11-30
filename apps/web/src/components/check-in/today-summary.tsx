import { Pencil } from "lucide-react";

import { Kicker } from "@/components/shell/page";
import { Button } from "@/components/ui/button";
import { calendarHref, dayLabel, monthOfDay } from "@/lib/calendar";
import { type CheckIn, dayColour } from "@/lib/check-in";
import { answerLabel, COLOUR_NAMES, QUESTIONS, summaryOf } from "@/lib/check-in-questions";

import { BackLink } from "./back-link";
import { DAY_DOT } from "./day-colours";
import { DeleteCheckIn } from "./delete-check-in";
import { GuestBanner } from "./guest-banner";

type TodaySummaryProps = {
  checkIn: CheckIn;
  /** False for a past day, opened from the calendar */
  isToday?: boolean;
  onChangeAnswers: () => void;
};

/** A day's saved answers (usually today's), shown when someone opens the check-in again. */
export function TodaySummary({ checkIn, isToday = true, onChangeAnswers }: TodaySummaryProps) {
  const colour = dayColour(checkIn);
  // A past day was opened from the calendar, so that's where to go back to, on its month
  const back = isToday ? "/" : calendarHref(monthOfDay(checkIn.date));

  return (
    <div className="mx-auto max-w-[860px]">
      <div className="mb-5">
        <BackLink href={back} />
      </div>
      <section className="rounded-[28px] border border-border bg-card px-[22px] py-7 shadow-[0_12px_35px_rgb(118_72_30/0.06)] md:px-12 md:py-11">
        <Kicker>{isToday ? "Today’s check-in" : dayLabel(checkIn.date)}</Kicker>
        <h1 className="mt-2 mb-2 text-[clamp(28px,4vw,40px)] leading-[1.1] font-extrabold tracking-[-0.03em]">
          {isToday ? "Here’s how today felt." : "Here’s how that day felt."}
        </h1>
        <p className="mb-6 text-base leading-[1.55] text-muted-foreground md:text-[17px]">
          {summaryOf(checkIn)}
        </p>

        <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {QUESTIONS.map((question) => (
            <div key={question.key} className="rounded-2xl bg-muted px-4 py-3">
              <dt className="text-sm font-bold text-muted-foreground">{question.title}</dt>
              <dd className="text-lg font-extrabold">{answerLabel(question.key, checkIn[question.key])}</dd>
            </div>
          ))}
          <div className="rounded-2xl bg-muted px-4 py-3">
            <dt className="text-sm font-bold text-muted-foreground">Flare day</dt>
            <dd className="text-lg font-extrabold">{checkIn.flare ? "Yes" : "No"}</dd>
          </div>
          {checkIn.note && (
            <div className="rounded-2xl bg-muted px-4 py-3 sm:col-span-2 lg:col-span-3">
              <dt className="text-sm font-bold text-muted-foreground">Note</dt>
              <dd className="text-base leading-[1.5] break-words">{checkIn.note}</dd>
            </div>
          )}
        </dl>

        <p className="mt-5 flex items-center gap-2 font-bold">
          <span aria-hidden className={`size-3.5 rounded-full ${DAY_DOT[colour]}`} />
          {isToday ? "Today’s colour" : "The day’s colour"}: {COLOUR_NAMES[colour]}
        </p>

        {/*
         * Side by side on computers, wrapping if the screen runs out of room;
         * stacked on phones. Asking "Delete...?" takes Delete's place in the
         * row, and Change answers stays at the top. The Back link above is
         * the way back, so there's no second one here.
         */}
        <div className="mt-7 flex flex-col gap-3 md:flex-row md:flex-wrap md:items-start">
          {/* Change answers and Delete are the same width on computers (Delete's words are the longer) */}
          <Button size="2xl" onClick={onChangeAnswers} className="md:min-w-64">
            Change answers <Pencil aria-hidden />
          </Button>
          {/* The question fills the rest of the row, its words wrapping, and only drops below when there's less room than this */}
          <DeleteCheckIn
            checkIn={checkIn}
            size="2xl"
            className="md:min-w-64"
            questionClassName="md:min-w-[280px] md:flex-1 md:basis-0"
          />
        </div>
      </section>

      <div className="mt-5">
        <GuestBanner />
      </div>
    </div>
  );
}
