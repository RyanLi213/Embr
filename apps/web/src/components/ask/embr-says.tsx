import { cn } from "@/lib/utils";

/** The little flame from the logo, marking what Ask Embr says */
export function EmbrMark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid h-[34px] w-[30px] shrink-0 -rotate-4 place-items-center rounded-[60%_40%_55%_45%/65%_48%_52%_35%] bg-ember text-base font-black text-white",
        className,
      )}
    >
      e
    </span>
  );
}

/** Something Ask Embr says: a white card beside the flame, on the left */
export function EmbrSays({
  children,
  className,
  mark,
}: {
  children: React.ReactNode;
  className?: string;
  /** Extra classes for the flame (for example, to flicker while thinking) */
  mark?: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <EmbrMark className={cn("mt-1", mark)} />
      <div
        className={cn(
          "min-w-0 flex-1 rounded-[22px] rounded-tl-md border border-border bg-card px-5 py-4 text-[17px] leading-[1.6] shadow-[0_12px_35px_rgb(118_72_30/0.06)] md:px-6",
          className,
        )}
      >
        <span className="sr-only">Ask Embr: </span>
        {children}
      </div>
    </div>
  );
}
