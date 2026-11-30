import { ChevronLeft, ChevronRight } from "lucide-react";

import { ColourKey } from "@/components/check-in/colour-key";
import { DAY_SQUARE } from "@/components/check-in/day-colours";
import { LoadFailed } from "@/components/check-in/load-failed";
import { LoadingOutline } from "@/components/loading/loading-outline";
import { Button } from "@/components/ui/button";
import { addMonths, dayLabel, describeDay, type Month, monthKey, monthLayout, whenIs } from "@/lib/calendar";
import { type CheckIn, type DayColour, dayColour } from "@/lib/check-in";
import type { WeekDay } from "@/lib/today";
import type { CheckInsState } from "@/lib/use-check-ins";
import { cn } from "@/lib/utils";

import { DayShape } from "./calendar-outline";
import { MonthPicker } from "./month-picker";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

// Seven equal columns, shared by the weekday names and the days below them, so they line up
const DAYS_GRID = "grid grid-cols-7 gap-[3px] md:gap-[7px]";

/** Empty squares before the 1st, so it sits under the right weekday */
function Blanks({ count }: { count: number }) {
  return Array.from({ length: count }, (_, i) => <span key={`blank-${i}`} aria-hidden />);
}

type MonthGridProps = {
  month: Month;
  /** Today's month: the calendar doesn't go past it */
  thisMonth: Month;
  /** Today as YYYY-MM-DD */
  today: string;
  /** The month's check-ins: loaded, still loading, or failed */
  state: CheckInsState;
  /** The day whose details are showing, if any */
  selected: string | null;
  onSelect: (date: string) => void;
  /** Show another month: the arrows, or one picked from the month picker */
  onShow: (month: Month) => void;
  className?: string;
};

/**
 * One month of days, Monday first, each coloured by its check-in. The arrows
 * and the month picker stay usable while a month loads or if it fails.
 */
export function MonthGrid({ month, thisMonth, today, state, selected, onSelect, onShow, className }: MonthGridProps) {
  const { blanks, dates } = monthLayout(month);

  return (
    <section
      aria-labelledby="month-heading"
      className={cn(
        "rounded-[22px] border border-border bg-card px-2.5 py-[17px] shadow-[0_6px_20px_rgb(55_36_21/0.035)] md:p-7",
        className,
      )}
    >
      <div className="mb-[22px] flex items-center justify-between px-1.5 md:px-0">
        <MonthButton label="Previous month" onClick={() => onShow(addMonths(month, -1))}>
          <ChevronLeft />
        </MonthButton>
        {/* Read out again when the month changes */}
        <h2 id="month-heading" aria-live="polite">
          <MonthPicker month={month} thisMonth={thisMonth} onPick={onShow} />
        </h2>
        {/* Off on this month: later months have no check-ins yet */}
        <MonthButton
          label="Next month"
          onClick={() => onShow(addMonths(month, 1))}
          disabled={monthKey(month) >= monthKey(thisMonth)}
        >
          <ChevronRight />
        </MonthButton>
      </div>

      {state.status === "failed" ? (
        <LoadFailed
          problem={state.problem}
          onRetry={state.retry}
          className="border-0 bg-transparent px-2 py-10"
        />
      ) : (
        <>
          <div className={DAYS_GRID}>
            {/* Each day's button already says its weekday, so screen readers skip these */}
            {WEEKDAYS.map((weekday) => (
              <span
                key={weekday}
                aria-hidden
                className="pt-[5px] pb-2 text-center text-[10px] font-black text-muted-foreground uppercase"
              >
                {weekday}
              </span>
            ))}
          </div>
          {state.status === "ready" ? (
            <div className={cn(DAYS_GRID, "mt-[3px] md:mt-[7px]")}>
              <Blanks count={blanks} />
              {dates.map((date) => (
                <DaySquare
                  key={date}
                  date={date}
                  when={whenIs(date, today)}
                  checkIn={state.checkIns[date]}
                  selected={date === selected}
                  onSelect={onSelect}
                />
              ))}
            </div>
          ) : (
            // Grey squares where the days go, until the month's check-ins arrive
            <LoadingOutline className={cn(DAYS_GRID, "mt-[3px] md:mt-[7px]")}>
              <Blanks count={blanks} />
              {dates.map((date) => (
                <DayShape key={date} />
              ))}
            </LoadingOutline>
          )}

          <ColourKey className="mt-[22px] justify-center gap-x-3 md:gap-x-5" />
        </>
      )}
    </section>
  );
}

type MonthButtonProps = {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: React.ReactNode;
};

function MonthButton({ label, onClick, disabled, children }: MonthButtonProps) {
  return (
    <Button
      variant="outline"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className="size-12 rounded-full bg-card text-muted-foreground [&_svg:not([class*='size-'])]:size-6"
    >
      {children}
    </Button>
  );
}

type DaySquareProps = {
  date: string;
  when: WeekDay["when"];
  checkIn: CheckIn | undefined;
  selected: boolean;
  onSelect: (date: string) => void;
};

/** One day. Future days can't be tapped: there is nothing to show yet. */
function DaySquare({ date, when, checkIn, selected, onSelect }: DaySquareProps) {
  const colour = checkIn ? dayColour(checkIn) : undefined;

  return (
    <button
      type="button"
      aria-label={`${dayLabel(date)}: ${describeDay(when, colour)}`}
      aria-pressed={selected}
      disabled={when === "future"}
      onClick={() => onSelect(date)}
      className={cn(
        "relative aspect-square min-h-[43px] rounded-[10px] border-2 border-transparent font-extrabold transition-transform md:min-h-12 md:rounded-[14px]",
        squareStyle(when, colour),
        selected && "scale-[0.96] border-foreground",
      )}
    >
      {Number(date.slice(8))}
      {colour && (
        <span
          aria-hidden
          className={cn(
            "absolute bottom-1 left-1/2 size-[7px] -translate-x-1/2 rounded-full md:bottom-2",
            DAY_SQUARE[colour].dot,
          )}
        />
      )}
    </button>
  );
}

function squareStyle(when: WeekDay["when"], colour: DayColour | undefined) {
  // Today keeps its colour once checked in, with an ember ring to find it
  if (colour) return cn(DAY_SQUARE[colour].square, when === "today" && "ring-2 ring-ember ring-offset-2");
  if (when === "today") return "bg-primary text-primary-foreground";
  if (when === "future") return "border-dashed border-[#e6dccd] text-muted-foreground";
  return "bg-[#faf8f4]";
}
