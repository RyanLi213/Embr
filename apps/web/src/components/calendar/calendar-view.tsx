"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import {
  addMonths,
  calendarHref,
  type Month,
  monthFromAddress,
  monthKey,
  monthOf,
  monthOfDay,
} from "@/lib/calendar";
import { toDateKey } from "@/lib/today";
import { useCheckIns, usePrefetchMonth } from "@/lib/use-check-ins";
import { useCurrentHour } from "@/lib/use-current-hour";

import { CalendarOutline, DetailsShapes } from "./calendar-outline";
import { DayDetails } from "./day-details";
import { MonthGrid } from "./month-grid";

/**
 * The month calendar and the picked day's details, side by side on computers.
 * The month shown lives in the address (`/calendar?month=2026-03`), so
 * refreshing, bookmarks and coming back from a check-in all keep it.
 */
export function CalendarView() {
  const hour = useCurrentHour();
  const requested = useSearchParams().get("month");
  const thisMonth = hour === null ? null : monthOf(hour);
  const month = thisMonth === null ? null : monthFromAddress(requested, thisMonth);
  const state = useCheckIns(month ? [month] : []);
  // Get the month before ready too, so going back shows it straight away
  usePrefetchMonth(month ? addMonths(month, -1) : null);
  // The day that was tapped, if any
  const [picked, setPicked] = useState<string | null>(null);
  const details = useRef<HTMLElement>(null);

  // A month the calendar can't show (like 2026-13, or one still to come) is
  // tidied out of the address, which then matches the month on screen
  const shown = month ? monthKey(month) : null;
  useEffect(() => {
    if (shown && requested !== null && requested !== shown) replaceAddress(calendarHref());
  }, [requested, shown]);

  function pickDay(date: string) {
    // Show the new day straight away, so the scroll below sees its real size
    flushSync(() => setPicked(date));
    // On phones the details sit below the calendar, out of sight. Scroll just
    // enough to show them; nothing moves if they're already in view.
    details.current?.scrollIntoView({ block: "nearest" });
  }

  // Today's date is only known in the browser
  if (hour === null || thisMonth === null || month === null) return <CalendarOutline />;

  const today = toDateKey(hour);
  const isThisMonth = monthKey(month) === monthKey(thisMonth);
  // A day tapped in another month doesn't count: at midnight the calendar can
  // move on to a new month by itself, where that day's check-in isn't loaded
  const tapped = picked !== null && monthKey(monthOfDay(picked)) === shown ? picked : null;
  // Until a day is tapped, this month shows today, and other months show nothing
  const selected = tapped ?? (isThisMonth ? today : null);

  const showMonth = (next: Month) => {
    replaceAddress(monthKey(next) === monthKey(thisMonth) ? calendarHref() : calendarHref(next));
    setPicked(null);
  };

  return (
    <div className="grid items-start gap-[22px] xl:grid-cols-[minmax(0,1.6fr)_minmax(270px,0.75fr)]">
      <MonthGrid
        month={month}
        thisMonth={thisMonth}
        today={today}
        state={state}
        selected={state.status === "ready" ? selected : null}
        onSelect={pickDay}
        onShow={showMonth}
        // With nothing to show beside it, the error spans the whole width
        className={state.status === "failed" ? "xl:col-span-2" : undefined}
      />
      {state.status === "ready" && (
        <DayDetails
          ref={details}
          date={selected}
          today={today}
          checkIn={selected ? state.checkIns[selected] : undefined}
        />
      )}
      {state.status === "loading" && <DetailsShapes className="loading-appear" />}
    </div>
  );
}

/**
 * Puts another month in the address without adding a step to the browser's
 * history, so Back leaves the calendar instead of stepping through months.
 * Next.js keeps `useSearchParams` in step with it, without a trip to the server.
 */
function replaceAddress(href: string) {
  window.history.replaceState(null, "", href);
}
