const LINE = "Good days, hard days, flare days. They all count.";

/**
 * A line that drifts sideways without end. The track holds the line twice
 * over, so when it has moved by half, it looks exactly like the start.
 */
export function Band() {
  return (
    <section className="band">
      <p className="sr-only">{LINE}</p>
      <div aria-hidden className="band-track">
        {[0, 1].map((half) => (
          <div key={half} className="band-half">
            {[0, 1, 2].map((copy) => (
              <span key={copy} className="band-item">
                {LINE}
                <span className="band-flame" />
              </span>
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}
