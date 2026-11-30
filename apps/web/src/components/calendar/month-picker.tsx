"use client";

import { ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover";
import { type Month, monthKey, monthLabel } from "@/lib/calendar";
import { useMonthCounts } from "@/lib/use-check-ins";
import { cn } from "@/lib/utils";

const SHORT_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

type MonthPickerProps = {
  /** The month the calendar is showing */
  month: Month;
  /** Today's month. Later months can't be picked: they have no check-ins yet. */
  thisMonth: Month;
  onPick: (month: Month) => void;
};

/**
 * The month's name above the calendar. Tapping it opens a year of months, each
 * with how many days were checked in, to jump straight to one.
 */
export function MonthPicker({ month, thisMonth, onPick }: MonthPickerProps) {
  const [open, setOpen] = useState(false);
  // The year the panel shows, changed with its own arrows
  const [year, setYear] = useState(month.year);
  // Numbers load only while the panel is open
  const counts = useMonthCounts(open ? year : null);
  const hintId = useId();
  // Focus starts on the month on screen, so keyboard users begin where they are
  const showing = useRef<HTMLButtonElement>(null);

  function openOrClose(next: boolean) {
    // Each time it opens, start at the year on screen
    if (next) setYear(month.year);
    setOpen(next);
  }

  function pick(picked: Month) {
    setOpen(false);
    onPick(picked);
  }

  const latest = monthKey(thisMonth);

  return (
    <Popover open={open} onOpenChange={openOrClose}>
      <PopoverTrigger
        aria-describedby={hintId}
        // A little smaller on phones, so the longest name ("September 2026") stays on one line between the arrows
        className="inline-flex h-12 items-center gap-1 rounded-xl px-2 text-xl font-extrabold tracking-[-0.02em] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 aria-expanded:bg-muted md:gap-1.5 md:px-3 md:text-2xl"
      >
        {monthLabel(month)}
        <ChevronDown aria-hidden className="size-4 text-muted-foreground md:size-5" />
      </PopoverTrigger>
      <span id={hintId} hidden>
        Choose a month
      </span>

      <PopoverContent
        initialFocus={showing}
        className="w-[min(340px,calc(100vw-24px))] gap-4 rounded-[22px] border border-border bg-card p-4 text-base shadow-[0_12px_35px_rgb(118_72_30/0.12)] ring-0 md:p-5"
      >
        <PopoverTitle className="sr-only">Choose a month</PopoverTitle>

        <div className="flex items-center justify-between">
          <YearButton label="Previous year" onClick={() => setYear(year - 1)}>
            <ChevronLeft />
          </YearButton>
          {/* Read out again when the year changes */}
          <p aria-live="polite" className="text-xl font-extrabold">
            {year}
          </p>
          <YearButton label="Next year" onClick={() => setYear(year + 1)} disabled={year >= thisMonth.year}>
            <ChevronRight />
          </YearButton>
        </div>

        <div className="grid grid-cols-4 gap-2">
          {SHORT_NAMES.map((name, index) => {
            const option = { year, month: index + 1 };
            const key = monthKey(option);
            const count = counts.status === "ready" ? counts.counts[key] : undefined;
            const isShowing = key === monthKey(month);
            // For screen readers and voice control: the words on the button come
            // first and in order ("Mar", then its number), so people can say what
            // they see, and the full name follows in brackets, so saying "March"
            // works too: "Mar (March), 2 check-ins, 2026", or "Mar (March) 2026"
            const full = new Date(year, index, 1).toLocaleDateString("en-CA", { month: "long" });
            const spoken = full === name ? name : `${name} (${full})`;
            const label = count
              ? `${spoken}, ${count} ${count === 1 ? "check-in" : "check-ins"}, ${year}`
              : `${spoken} ${year}`;

            return (
              <button
                key={key}
                ref={isShowing ? showing : undefined}
                type="button"
                aria-label={label}
                aria-current={isShowing ? "true" : undefined}
                disabled={key > latest}
                onClick={() => pick(option)}
                className={cn(
                  "flex h-14 flex-col items-center justify-center rounded-[14px] border-2 border-transparent font-extrabold outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                  "disabled:border-dashed disabled:border-[#e6dccd] disabled:font-bold disabled:text-muted-foreground",
                  isShowing ? "bg-primary text-primary-foreground" : "bg-[#faf8f4] enabled:hover:bg-muted",
                )}
              >
                {name}
                {/* Always there, so every month is the same height while numbers load */}
                <span
                  aria-hidden
                  className={cn(
                    "h-4 text-xs leading-4 font-bold",
                    isShowing ? "text-primary-foreground/85" : "text-muted-foreground",
                  )}
                >
                  {/* The space keeps "Mar" and the number two words, though it doesn't show */}
                  {count === undefined ? "" : ` ${count}`}
                </span>
              </button>
            );
          })}
        </div>

        <p className="text-center text-sm text-muted-foreground">Numbers: days checked in</p>
        {counts.status === "failed" && (
          <p className="-mt-2 text-center text-sm font-bold text-destructive">
            Couldn’t load how many days you checked in.
          </p>
        )}

        <Button
          variant="outline"
          size="xl"
          disabled={monthKey(month) === latest}
          onClick={() => pick(thisMonth)}
          className="w-full"
        >
          This month
        </Button>
      </PopoverContent>
    </Popover>
  );
}

type YearButtonProps = {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: React.ReactNode;
};

function YearButton({ label, onClick, disabled, children }: YearButtonProps) {
  return (
    <Button
      variant="outline"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className="size-11 rounded-full bg-card text-muted-foreground [&_svg:not([class*='size-'])]:size-5"
    >
      {children}
    </Button>
  );
}
