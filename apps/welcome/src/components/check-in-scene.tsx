import {
  COLOUR_NAMES,
  EXAMPLE_NOTE,
  EXAMPLE_QUESTIONS,
  EXAMPLE_RESULT,
} from "@/lib/content";
import { vars } from "@/lib/vars";

/** Beside the phone: what each step is, lit up as the phone reaches it */
const STEP_NAMES = [...EXAMPLE_QUESTIONS.map((question) => question.title), "Note", "Saved"];
const NOTE_STEP = EXAMPLE_QUESTIONS.length;
const SAVED_STEP = NOTE_STEP + 1;

/**
 * The pinned phone: it stays on screen while an example check-in plays out
 * in it, one screen per step, as you scroll. Without motion it shows the
 * finished check-in.
 */
export function CheckInScene() {
  return (
    <section
      data-scene
      data-steps={STEP_NAMES.length}
      className="scene"
      style={vars({ "--scene-h": "430vh" })}
      aria-labelledby="check-in-title"
    >
      <div className="scene-stage">
        <div className="container-x grid w-full items-center gap-8 md:grid-cols-[minmax(0,1fr)_auto] md:gap-16">
          <div className="max-w-xl">
            <h2 id="check-in-title" className="section-title">
              Tell Embr how today went
            </h2>
            <p className="lead mt-5">
              A few quick questions, answered in words instead of numbers. Add a note if you want
              to remember something.
            </p>
            <ol aria-hidden className="step-index mt-10">
              {STEP_NAMES.map((name, index) => (
                <li key={name} data-at={index} className="step-index-item">
                  <span className="step-index-dot" />
                  {name}
                </li>
              ))}
            </ol>
            <p className="sr-only">
              An example check-in: pain, a whisper; stiffness, a little tight; energy, low glow;
              spirits, steady; overall, getting by; not a flare day. Note: {EXAMPLE_NOTE} Embr
              saves it as an okay day.
            </p>
          </div>

          <div aria-hidden className="flex justify-center">
            <div className="phone">
              <div className="phone-screen">
                <div className="phone-island" />
                <div className="phone-header">
                  <span>Check-in</span>
                  <span className="phone-day">Tuesday</span>
                </div>
                <div className="phone-progress">
                  <span />
                </div>
                <div className="phone-steps">
                  {EXAMPLE_QUESTIONS.map((question, index) => (
                    <div key={question.title} data-at={index} className="phone-step">
                      <p className="phone-question">{question.question}</p>
                      {question.help && <p className="phone-help">{question.help}</p>}
                      <ul className="phone-answers">
                        {question.answers.map((answer, answerIndex) => (
                          <li
                            key={answer}
                            className={
                              answerIndex === question.picked ? "answer answer-picked" : "answer"
                            }
                          >
                            <span className="answer-fill" />
                            <span className="relative">{answer}</span>
                            {answerIndex === question.picked && (
                              <span className="answer-check">✓</span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}

                  <div data-at={NOTE_STEP} className="phone-step">
                    <p className="phone-question">Anything to remember?</p>
                    <p className="phone-note">
                      {[...EXAMPLE_NOTE].map((letter, index) => (
                        <span key={index} className="note-letter" style={vars({ "--i": index })}>
                          {letter}
                        </span>
                      ))}
                    </p>
                  </div>

                  <div data-at={SAVED_STEP} className="phone-step phone-saved">
                    <p className="phone-question">Saved for Tuesday</p>
                    <div className="saved-swatch" />
                    <p className="saved-colour">{COLOUR_NAMES[EXAMPLE_RESULT.colour]} day</p>
                    <p className="saved-summary">{EXAMPLE_RESULT.summary}</p>
                    <p className="saved-note">“{EXAMPLE_NOTE}”</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
