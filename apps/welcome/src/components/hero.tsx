import { Fragment } from "react";

import { vars } from "@/lib/vars";

import { TryEmbr } from "./try-embr";

const TYPED_LINE = "A daily companion for living with arthritis,";
const PHRASES = [
  "for the good days.",
  "for the hard days.",
  "for the flare days.",
  "for every day in between.",
];

const TYPE_START_MS = 350;
const MS_PER_LETTER = 26;

/**
 * When each letter of the typed line appears: a little after the one before
 * it. Spaces count too, so the rhythm matches real typing. Worked out once,
 * since the line never changes.
 */
const WORDS = TYPED_LINE.split(" ").map((word, wordIndex, words) => {
  const lettersBefore = words.slice(0, wordIndex).join(" ").length + (wordIndex > 0 ? 1 : 0);
  return [...word].map((letter, letterIndex) => ({
    letter,
    delay: TYPE_START_MS + (lettersBefore + letterIndex) * MS_PER_LETTER,
  }));
});
const TYPED_MS = TYPE_START_MS + TYPED_LINE.length * MS_PER_LETTER;

/**
 * The opening: the first line types in letter by letter, then the second
 * line keeps changing. The text and button rise in after the typing.
 */
export function Hero() {
  const typedMs = TYPED_MS;

  return (
    <section className="hero relative isolate overflow-hidden" aria-labelledby="hero-title">
      <div aria-hidden className="hero-glow-ignite">
        <div className="hero-glow" />
      </div>

      <div className="container-x relative pt-[clamp(5rem,16vh,10rem)] pb-[clamp(5rem,14vh,9rem)]">
        <h1 id="hero-title" className="hero-title">
          <span className="sr-only">
            A daily companion for living with arthritis, for the good days, the hard days, the
            flare days, and every day in between.
          </span>
          <span aria-hidden className="block">
            {WORDS.map((letters, wordIndex) => (
              <Fragment key={wordIndex}>
                <span className="inline-block whitespace-nowrap">
                  {letters.map(({ letter, delay }) => (
                    <span key={delay} className="type-letter" style={vars({ "--d": `${delay}ms` })}>
                      {letter}
                    </span>
                  ))}
                  {wordIndex === WORDS.length - 1 && (
                    <span className="type-caret" style={vars({ "--d": `${typedMs}ms` })} />
                  )}
                </span>
                {wordIndex < WORDS.length - 1 && " "}
              </Fragment>
            ))}
          </span>
          <span aria-hidden className="phrases" style={vars({ "--start": `${typedMs + 150}ms` })}>
            {PHRASES.map((phrase, index) => (
              <span key={phrase} className="phrase" style={vars({ "--k": index })}>
                <span className="phrase-sharp">{phrase}</span>
                <span className="phrase-blur">{phrase}</span>
              </span>
            ))}
          </span>
        </h1>

        <p
          className="rise mt-7 max-w-[34rem] text-lg text-navy-soft md:text-[1.375rem] md:leading-[1.6]"
          style={vars({ "--d": `${typedMs}ms` })}
        >
          Check in once a day in a few words. Embr turns your days into a picture you and your
          doctor can see.
        </p>
        <div className="rise mt-9" style={vars({ "--d": `${typedMs + 150}ms` })}>
          <TryEmbr />
        </div>
        <p
          className="rise mt-4 text-[0.95rem] font-semibold text-navy-soft"
          style={vars({ "--d": `${typedMs + 300}ms` })}
        >
          No account needed.
        </p>
      </div>
    </section>
  );
}
