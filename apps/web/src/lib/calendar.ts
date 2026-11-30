/**
 * Helpers for the month calendar. Like the rest of the app, everything uses
 * the visitor's own clock and time zone.
 */

import type { DayColour } from "./check-in";
import { formatDateLabel, toDateKey, type WeekDay } from "./today";

/** A month of a year. `month` counts from 1 (January) to 12 (December). */
export type Month = { year: number; month: number };

/** The month a moment falls in */
export function monthOf(time: number): Month {
  const date = new Date(time);
  return { year: date.getFullYear(), month: date.getMonth() + 1 };
}

/** The month `count` months later, or earlier when `count` is negative */
export function addMonths({ year, month }: Month, count: number): Month {
  // Date rolls over by itself: month 13 becomes January of the next year
  const date = new Date(year, month - 1 + count, 1);
  return { year: date.getFullYear(), month: date.getMonth() + 1 };
}

/** The month a day (YYYY-MM-DD) is in */
export function monthOfDay(date: string): Month {
  const [year, month] = date.split("-").map(Number);
  return { year, month };
}

/** A short name for a month, for example "2026-11" */
export function monthKey({ year, month }: Month): string {
  return `${year}-${String(month).padStart(2, "0")}`;
}

/** The first and last day of a month, as YYYY-MM-DD */
export function monthRange(month: Month): { from: string; to: string } {
  const { dates } = monthLayout(month);
  return { from: dates[0], to: dates[dates.length - 1] };
}

/** The first and last day of a year, as YYYY-MM-DD */
export function yearRange(year: number): { from: string; to: string } {
  return { from: `${year}-01-01`, to: `${year}-12-31` };
}

/** How many of these days fall in each month, by month key ("2026-11"). Months with none are left out. */
export function countByMonth(dates: Iterable<string>): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const date of dates) {
    const key = date.slice(0, 7);
    counts[key] = (counts[key] ?? 0) + 1;
  }
  return counts;
}

/**
 * The month the calendar's address asks for (`?month=2026-03`), when it's a
 * real month up to this one. Anything else (missing, `2026-13`, a month still
 * to come, `hello`) means this month.
 */
export function monthFromAddress(requested: string | null | undefined, thisMonth: Month): Month {
  // Four-digit years only: JavaScript reads years below 100 as 1900s
  if (!requested || !/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(requested)) return thisMonth;
  const month = monthOfDay(`${requested}-01`);
  // Month keys sort in the same order as the months themselves
  return monthKey(month) > monthKey(thisMonth) ? thisMonth : month;
}

/** The calendar's address for a month, or plain `/calendar` for this month */
export function calendarHref(month?: Month): string {
  return month ? `/calendar?month=${monthKey(month)}` : "/calendar";
}

/** The day `count` days later, or earlier when `count` is negative (YYYY-MM-DD) */
export function addDays(date: string, count: number): string {
  const [year, month, day] = date.split("-").map(Number);
  return toDateKey(new Date(year, month - 1, day + count));
}

/** The months these days fall in, each once, in order */
export function monthsOfDays(dates: readonly string[]): Month[] {
  const months = new Map(dates.map((date) => [date.slice(0, 7), monthOfDay(date)]));
  return [...months.values()];
}

/**
 * The day a check-in page is for: the day asked for in its address
 * (`?date=YYYY-MM-DD`) when that's a real day up to today, otherwise today.
 */
export function checkInDayFrom(requested: string | undefined, today: string): string {
  if (!requested || !/^\d{4}-\d{2}-\d{2}$/.test(requested)) return today;
  // A day like Feb 30 rolls over to another date, so it isn't a real day
  if (addDays(requested, 0) !== requested) return today;
  return requested <= today ? requested : today;
}

/** How many days back people can still add a check-in they missed */
export const MISSED_DAY_LIMIT = 7;

/** Whether a day with no check-in can still get one: today, or one of the last 7 days */
export function canStillCheckIn(date: string, today: string): boolean {
  return date <= today && date >= addDays(today, -MISSED_DAY_LIMIT);
}

/** For example "November 2026" */
export function monthLabel({ year, month }: Month): string {
  return new Date(year, month - 1, 1).toLocaleDateString("en-CA", {
    month: "long",
    year: "numeric",
  });
}

export type MonthLayout = {
  /** Empty squares before the 1st, so it sits under the right weekday */
  blanks: number;
  /** Every day of the month, as YYYY-MM-DD */
  dates: string[];
};

/** How a month sits on a calendar whose weeks start on Monday, as in the design. */
export function monthLayout({ year, month }: Month): MonthLayout {
  const first = new Date(year, month - 1, 1);
  // Day 0 of the next month is the last day of this one: 28, 29, 30 or 31
  const length = new Date(year, month, 0).getDate();
  return {
    blanks: (first.getDay() + 6) % 7, // getDay() counts from Sunday = 0
    dates: Array.from({ length }, (_, i) => toDateKey(new Date(year, month - 1, i + 1))),
  };
}

/** A day (YYYY-MM-DD) in words, for example "Sunday, November 22" */
export function dayLabel(date: string): string {
  const [year, month, day] = date.split("-").map(Number);
  return formatDateLabel(new Date(year, month - 1, day).getTime());
}

/** Whether a day (YYYY-MM-DD) is before, on or after today */
export function whenIs(date: string, today: string): WeekDay["when"] {
  // Dates written as YYYY-MM-DD sort in the same order as the days themselves
  if (date < today) return "past";
  if (date === today) return "today";
  return "future";
}

// What a screen reader says for a day with no check-in
const NO_CHECK_IN: Record<WeekDay["when"], string> = {
  past: "no check-in",
  today: "today, not checked in yet",
  future: "still to come",
};

/** What a screen reader says about a day, for example "today, good day" */
export function describeDay(when: WeekDay["when"], colour: DayColour | undefined): string {
  if (!colour) return NO_CHECK_IN[when];
  return when === "today" ? `today, ${colour} day` : `${colour} day`;
}
