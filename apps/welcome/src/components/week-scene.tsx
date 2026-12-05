import { COLOUR_NAMES, EXAMPLE_WEEK } from "@/lib/content";
import { vars } from "@/lib/vars";

/** A slight, uneven tilt per card, so the row looks laid out by hand */
const TILTS = [-2, 1.5, -1, 2, -1.5, 1, -2];

/**
 * A week of example days as cards that slide sideways while you scroll
 * down, each floating gently. Without motion they wrap onto rows.
 */
export function WeekScene() {
  return (
    <section
      data-scene
      className="scene week-scene"
      style={vars({ "--scene-h": "330vh" })}
      aria-labelledby="week-title"
    >
      <div className="scene-stage week-stage">
        <div className="container-x">
          <h2 id="week-title" className="section-title">
            A week with Embr
          </h2>
        </div>
        <ol data-track className="week-track">
          {EXAMPLE_WEEK.map((day, index) => (
            <li
              key={day.day}
              className="week-card"
              style={vars({
                "--tilt": `${TILTS[index]}deg`,
                "--float-delay": `${-index * 0.9}s`,
                "--day": `var(--color-day-${day.colour})`,
              })}
            >
              <div aria-hidden className="week-swatch" />
              <p className="week-day">{day.day}</p>
              <p className="week-colour">
                <span aria-hidden className="dot" />
                {COLOUR_NAMES[day.colour]} day
              </p>
              <p className="week-note">{day.note}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
