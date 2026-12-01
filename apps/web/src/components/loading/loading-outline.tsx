import { cn } from "@/lib/utils";

/**
 * Grey shapes of what's loading, so a slow load (the API or the database
 * waking up) looks like loading instead of an empty, broken page. They fade
 * in only after a moment, so a quick load never flickers, and screen readers
 * hear what's loading.
 */
export function LoadingOutline({
  label = "Loading your check-ins",
  className,
  children,
}: {
  /** What screen readers hear */
  label?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div role="status" className={cn("loading-appear", className)}>
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}

/** One grey shape: a line of text, a button or a square. Pulses gently, unless motion is turned down. */
export function Bar({ className }: { className?: string }) {
  return <div aria-hidden className={cn("rounded-full bg-border motion-safe:animate-pulse", className)} />;
}

const CARD = "rounded-[28px] border border-border bg-card px-[22px] py-7 md:px-12 md:py-11";

/** The shape of a big card (a check-in, or moving check-ins): a label, a heading, text, answers and a button */
export function CardOutline() {
  return (
    <LoadingOutline className="mx-auto max-w-[860px]">
      <div className={CARD}>
        <Bar className="h-3 w-28" />
        <Bar className="mt-4 h-9 w-3/4 rounded-xl" />
        <Bar className="mt-3 h-4 w-2/3" />
        <div className="mt-7 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }, (_, i) => (
            <Bar key={i} className="h-[72px] rounded-2xl" />
          ))}
        </div>
        <Bar className="mt-7 h-14 w-56" />
      </div>
    </LoadingOutline>
  );
}
