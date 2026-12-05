import {
  COLOUR_NAMES,
  countDays,
  EXAMPLE_MONTH,
  HARD_STRETCH,
  HARD_STRETCH_NOTE,
  type DayColour,
} from "@/lib/content";
import { vars } from "@/lib/vars";

const ROWS = [
  {
    title: "See your month in colour",
    text: "Every day you check in gets a colour: good, okay, hard or flare. Weeks that were hard to put into words start to show.",
  },
  {
    title: "Notice what changes",
    text: "Look back and see when the hard stretches came, and what you wrote on those days.",
  },
  {
    title: "Bring it to your appointment",
    text: "Your rheumatologist sees you for a few minutes. Show them how the months in between really went.",
  },
];

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const COLOURS: DayColour[] = ["good", "okay", "hard", "flare"];

/**
 * Where the hard stretch sits in the month's grid (the month starts on a
 * Monday). Both ends are given: the ring and note are positioned absolutely,
 * and for those a missing end line means the grid's outer edge.
 */
const STRETCH_START = HARD_STRETCH.from - 1;
const STRETCH_AREA = {
  gridRow: `${Math.floor(STRETCH_START / 7) + 1} / span 1`,
  gridColumn: `${(STRETCH_START % 7) + 1} / span ${HARD_STRETCH.to - HARD_STRETCH.from + 1}`,
};

/**
 * Pinned rows: the text stays put while the month beside it changes. First
 * it colours in day by day, then the hard stretch stands out with its note,
 * then the month is summed up for an appointment. Without motion it shows
 * all three rows and the finished month.
 */
export function MonthScene() {
  const counts = countDays(EXAMPLE_MONTH);

  return (
    <section
      data-scene
      data-steps={ROWS.length}
      className="scene month-scene"
      style={vars({ "--scene-h": "360vh" })}
    >
      <div className="scene-stage">
        <div className="container-x grid w-full items-center gap-10 md:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] md:gap-16">
          <div className="row-stack">
            {ROWS.map((row, index) => (
              <div key={row.title} data-at={index} className="row-copy">
                <h2 className="section-title">{row.title}</h2>
                <p className="lead mt-5 max-w-md">{row.text}</p>
              </div>
            ))}
          </div>

          <div aria-hidden className="month-visual">
            <div className="month-card">
              <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-3">
                <p className="month-name">March</p>
                <ul className="month-legend">
                  {COLOURS.map((colour) => (
                    <li key={colour}>
                      <span className="dot" style={vars({ "--day": `var(--color-day-${colour})` })} />
                      {COLOUR_NAMES[colour]}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="month-weekdays">
                {WEEKDAYS.map((weekday) => (
                  <span key={weekday}>{weekday}</span>
                ))}
              </div>
              <div className="month-grid">
                {EXAMPLE_MONTH.map((colour, index) => {
                  const day = index + 1;
                  const inStretch = day >= HARD_STRETCH.from && day <= HARD_STRETCH.to;
                  return (
                    <span
                      key={day}
                      className={inStretch ? "day day-in-stretch" : "day"}
                      style={vars({ "--i": index, "--day": `var(--color-day-${colour})` })}
                    >
                      <span className="day-fill" />
                    </span>
                  );
                })}
                <span className="stretch-ring" style={STRETCH_AREA} />
                <span className="stretch-note" style={STRETCH_AREA}>
                  {HARD_STRETCH_NOTE}
                </span>
              </div>
            </div>

            <div className="glance-card">
              <p className="glance-title">March at a glance</p>
              <ul className="glance-list">
                {COLOURS.map((colour) => (
                  <li key={colour}>
                    <span className="dot" style={vars({ "--day": `var(--color-day-${colour})` })} />
                    <span>{COLOUR_NAMES[colour]}</span>
                    <span className="glance-count">{counts[colour]} days</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>
      <p className="sr-only">
        An example month: {counts.good} good days, {counts.okay} okay, {counts.hard} hard and{" "}
        {counts.flare} flare days, with a hard stretch from the {HARD_STRETCH.from}th to the{" "}
        {HARD_STRETCH.to}th. Its note says: {HARD_STRETCH_NOTE}
      </p>
    </section>
  );
}
