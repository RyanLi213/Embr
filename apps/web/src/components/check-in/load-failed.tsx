import { RotateCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Shown when a signed-in person's check-ins couldn't be loaded from their account. */
export function LoadFailed({ onRetry, className }: { onRetry: () => void; className?: string }) {
  return (
    <div
      role="alert"
      className={cn("rounded-[22px] border border-border bg-card px-[22px] py-7 text-center", className)}
    >
      <p className="text-lg font-extrabold">Couldn’t load your check-ins</p>
      <p className="mt-1 text-muted-foreground">Check your connection, then try again.</p>
      <Button size="xl" variant="outline" className="mt-5" onClick={onRetry}>
        <RotateCw aria-hidden /> Try again
      </Button>
    </div>
  );
}
