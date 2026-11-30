import { ArrowRight, Pencil } from "lucide-react";
import Link from "next/link";

import { Kicker } from "@/components/shell/page";
import { Button, buttonVariants } from "@/components/ui/button";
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
  const back = isToday
    ? { href: "/", label: "Back to home" }
    : { href: calendarHref(monthOfDay(checkIn.date)), label: "Back to calendar" };

  return (
    <div className="mx-auto max-w-[860px]">
      <div className="mb-5">
        <BackLink href={back.href} />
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

        <div className="mt-7 flex flex-col gap-3 md:flex-row">
          <Button size="2xl" onClick={onChangeAnswers}>
            Change answers <Pencil aria-hidden />
          </Button>
          {/* Today's Back link at the top already goes home, so only a past day gets a second way back */}
          {!isToday && (
            <Link href={back.href} className={buttonVariants({ variant: "outline", size: "2xl" })}>
              {back.label} <ArrowRight aria-hidden />
            </Link>
          )}
        </div>

        <DeleteCheckIn checkIn={checkIn} className="mt-6" />
      </section>

      <div className="mt-5">
        <GuestBanner />
      </div>
    </div>
  );
}
