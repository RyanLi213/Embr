import { COMING_NEXT } from "@/lib/content";

/**
 * The bigger picture. The heading stays beside the list on wide screens,
 * and each idea brightens as it reaches the middle of the screen. Dim ideas
 * sit a little to the right; "clip" stops that widening a phone's page
 * without breaking the sticky heading, as "hidden" would.
 */
export function ComingNext() {
  return (
    <section aria-labelledby="coming-title" className="overflow-x-clip">
      <div className="container-x grid gap-14 py-[clamp(6rem,16vh,10rem)] md:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] md:gap-20">
        <div data-reveal className="md:sticky md:top-36 md:self-start">
          <h2 id="coming-title" className="section-title">
            Where Embr is going
          </h2>
          <p className="lead mt-5 max-w-md">
            Embr starts with a daily check-in. Here’s what we’re building next.
          </p>
        </div>
        <ul className="grid gap-[clamp(3.5rem,12vh,7rem)] md:pt-[12vh] md:pb-[24vh]">
          {COMING_NEXT.map((item) => (
            <li key={item.title} data-lit className="coming-item">
              <h3 className="coming-title">{item.title}</h3>
              <p className="lead mt-4 max-w-lg">{item.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
