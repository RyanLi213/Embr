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
         * Stacked on phones. On computers, Change answers and Delete sit side
         * by side in two equal columns, which the browser sizes to the longer
         * button (Delete), so both are exactly as wide as Delete's words need,
         * whatever the system's font. While "Delete...?" is asked, the row
         * becomes a plain row instead, so the question can take the rest of
         * it (wrapping below only when there's less room than its minimum).
         * The Back link above is the way back, so there's no second one here.
         */}
        <div className="mt-7 flex flex-col gap-3 md:grid md:w-fit md:auto-cols-fr md:grid-flow-col md:items-start md:has-[[role=group]]:flex md:has-[[role=group]]:w-auto md:has-[[role=group]]:flex-row md:has-[[role=group]]:flex-wrap">
          <Button size="2xl" onClick={onChangeAnswers}>
            Change answers <Pencil aria-hidden />
          </Button>
          <DeleteCheckIn
            checkIn={checkIn}
            size="2xl"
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
