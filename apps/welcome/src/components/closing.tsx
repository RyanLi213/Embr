import { Logo } from "./logo";
import { TryEmbr } from "./try-embr";

/** The closing line and the button once more */
export function Closing() {
  return (
    <section className="relative isolate overflow-hidden" aria-labelledby="closing-title">
      <div aria-hidden className="closing-glow" />
      <div data-reveal className="container-x py-[clamp(6rem,20vh,12rem)]">
        <h2 id="closing-title" className="closing-title">
          Start with today.
        </h2>
        <div className="mt-10">
          <TryEmbr />
        </div>
      </div>
    </section>
  );
}

/** The small print */
export function Footer() {
  return (
    <footer className="border-t border-line">
      <div className="container-x flex flex-col gap-4 py-10 md:flex-row md:items-center md:justify-between">
        <Logo />
        <p className="max-w-md text-[0.95rem] text-navy-soft">
          Embr helps you keep track of how you feel. It doesn’t diagnose or give medical advice.
        </p>
      </div>
    </footer>
  );
}
