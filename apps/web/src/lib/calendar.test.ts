import { describe, expect, it } from "vitest";

import {
  addDays,
  addMonths,
  calendarHref,
  canStillCheckIn,
  checkInDayFrom,
  countByMonth,
  dayLabel,
  describeDay,
  monthFromAddress,
  monthKey,
  monthLabel,
  monthLayout,
  monthOf,
  monthOfDay,
  monthRange,
  monthsOfDays,
  whenIs,
  yearRange,
} from "./calendar";

describe("monthOf", () => {
  it("counts months from 1, not 0 like JavaScript does", () => {
    expect(monthOf(new Date(2026, 10, 22, 19).getTime())).toEqual({ year: 2026, month: 11 });
  });
});

describe("addMonths", () => {
  it.each([
    { name: "goes back a month", from: { year: 2026, month: 11 }, count: -1, to: { year: 2026, month: 10 } },
    { name: "goes back into last year", from: { year: 2026, month: 1 }, count: -1, to: { year: 2025, month: 12 } },
    { name: "goes forward into next year", from: { year: 2026, month: 12 }, count: 1, to: { year: 2027, month: 1 } },
    { name: "goes back more than a year", from: { year: 2026, month: 3 }, count: -15, to: { year: 2024, month: 12 } },
    { name: "stays put for 0", from: { year: 2026, month: 11 }, count: 0, to: { year: 2026, month: 11 } },
  ])("$name", ({ from, count, to }) => {
    expect(addMonths(from, count)).toEqual(to);
  });
});

describe("monthLabel", () => {
  it("writes the month and year", () => {
    expect(monthLabel({ year: 2026, month: 11 })).toBe("November 2026");
  });
});

describe("monthLayout", () => {
  it("pushes a month that starts on Sunday to the end of the first week", () => {
    const { blanks, dates } = monthLayout({ year: 2026, month: 11 }); // November 1 is a Sunday

    expect(blanks).toBe(6);
    expect(dates).toHaveLength(30);
    expect(dates[0]).toBe("2026-11-01");
    expect(dates.at(-1)).toBe("2026-11-30");
  });

  it("needs no blanks when a month starts on Monday", () => {
    expect(monthLayout({ year: 2026, month: 6 }).blanks).toBe(0); // June 1 is a Monday
  });

  it.each([
    { name: "a 31-day month", year: 2026, month: 12, days: 31 },
    { name: "February", year: 2026, month: 2, days: 28 },
    { name: "February in a leap year", year: 2028, month: 2, days: 29 },
  ])("has the right number of days in $name", ({ year, month, days }) => {
    expect(monthLayout({ year, month }).dates).toHaveLength(days);
  });
});

describe("dayLabel", () => {
  it("writes a saved date in words", () => {
    expect(dayLabel("2026-11-22")).toBe("Sunday, November 22");
  });
});

describe("whenIs", () => {
  it.each([
    { date: "2026-11-21", when: "past" },
    { date: "2026-11-22", when: "today" },
    { date: "2026-11-23", when: "future" },
    { date: "2025-12-31", when: "past" },
    { date: "2027-01-01", when: "future" },
  ])("calls $date $when", ({ date, when }) => {
    expect(whenIs(date, "2026-11-22")).toBe(when);
  });
});

describe("describeDay", () => {
  it.each([
    { when: "past", colour: "good", says: "good day" },
    { when: "today", colour: "flare", says: "today, flare day" },
    { when: "past", colour: undefined, says: "no check-in" },
    { when: "today", colour: undefined, says: "today, not checked in yet" },
    { when: "future", colour: undefined, says: "still to come" },
  ] as const)("says “$says”", ({ when, colour, says }) => {
    expect(describeDay(when, colour)).toBe(says);
  });
});

describe("month helpers for loading check-ins", () => {
  it("finds the month a day is in, and names it", () => {
    expect(monthOfDay("2026-11-22")).toEqual({ year: 2026, month: 11 });
    expect(monthKey({ year: 2026, month: 3 })).toBe("2026-03");
  });

  it("gives a month's first and last day, whatever its length", () => {
    expect(monthRange({ year: 2026, month: 11 })).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(monthRange({ year: 2028, month: 2 })).toEqual({ from: "2028-02-01", to: "2028-02-29" });
  });

  it("lists the months some days fall in, each once", () => {
    expect(monthsOfDays(["2026-11-30", "2026-12-06"])).toEqual([
      { year: 2026, month: 11 },
      { year: 2026, month: 12 },
    ]);
    expect(monthsOfDays(["2026-11-16", "2026-11-22"])).toEqual([{ year: 2026, month: 11 }]);
  });

  it("gives a year's first and last day", () => {
    expect(yearRange(2026)).toEqual({ from: "2026-01-01", to: "2026-12-31" });
  });

  it("counts the days in each month, leaving out months with none", () => {
    expect(countByMonth(["2026-03-01", "2026-03-14", "2026-11-22", "2025-03-02"])).toEqual({
      "2026-03": 2,
      "2026-11": 1,
      "2025-03": 1,
    });
    expect(countByMonth([])).toEqual({});
  });
});

describe("the month in the calendar's address", () => {
  const thisMonth = { year: 2026, month: 11 };

  it.each([
    { name: "a past month", address: "2026-03", month: { year: 2026, month: 3 } },
    { name: "a month years back", address: "2019-12", month: { year: 2019, month: 12 } },
    { name: "this month", address: "2026-11", month: thisMonth },
  ])("opens $name", ({ address, month }) => {
    expect(monthFromAddress(address, thisMonth)).toEqual(month);
  });

  it.each([
    { name: "no month", address: null },
    { name: "an empty month", address: "" },
    { name: "a month that doesn't exist", address: "2026-13" },
    { name: "month zero", address: "2026-00" },
    { name: "a month still to come", address: "2026-12" },
    { name: "next year", address: "2027-05" },
    { name: "a month without its leading zero", address: "2026-3" },
    { name: "a whole day", address: "2026-03-14" },
    { name: "a two-digit year", address: "0050-01" },
    { name: "words", address: "hello" },
  ])("falls back to this month for $name", ({ address }) => {
    expect(monthFromAddress(address, thisMonth)).toEqual(thisMonth);
  });

  it("writes a month's address, and plain /calendar for this month", () => {
    expect(calendarHref({ year: 2026, month: 3 })).toBe("/calendar?month=2026-03");
    expect(calendarHref()).toBe("/calendar");
  });
});

describe("days", () => {
  it("counts days forward and back, across months and years", () => {
    expect(addDays("2026-11-22", -7)).toBe("2026-11-15");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  });

  it("lets a missed day be checked in for up to 7 days back, but not later or sooner", () => {
    const today = "2026-11-22";
    expect(canStillCheckIn("2026-11-22", today)).toBe(true);
    expect(canStillCheckIn("2026-11-15", today)).toBe(true);
    expect(canStillCheckIn("2026-11-14", today)).toBe(false);
    expect(canStillCheckIn("2026-11-23", today)).toBe(false);
  });

  it("uses the day asked for in the address only when it's a real day, up to today", () => {
    const today = "2026-11-22";
    expect(checkInDayFrom("2026-11-20", today)).toBe("2026-11-20");
    expect(checkInDayFrom("2026-01-01", today)).toBe("2026-01-01");
    expect(checkInDayFrom(undefined, today)).toBe(today);
    expect(checkInDayFrom("2026-11-23", today)).toBe(today);
    expect(checkInDayFrom("2026-02-30", today)).toBe(today);
    expect(checkInDayFrom("yesterday", today)).toBe(today);
  });
});
