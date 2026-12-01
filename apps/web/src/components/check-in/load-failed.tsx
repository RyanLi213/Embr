import { LogIn, RotateCw } from "lucide-react";
import Link from "next/link";

import { Button, buttonVariants } from "@/components/ui/button";
import { type Problem, problemText, problemTitle } from "@/lib/problems";
import { cn } from "@/lib/utils";

/**
 * What to do about a problem: "Sign in" when the sign-in has expired (trying
 * again wouldn't help), otherwise "Try again".
 */
export function ProblemAction({
  problem,
  onRetry,
  className,
}: {
  problem: Problem;
  onRetry: () => void;
  className?: string;
}) {
  if (problem === "signed-out") {
    return (
      <Link href="/sign-in" className={buttonVariants({ size: "xl", variant: "outline", className })}>
        <LogIn aria-hidden /> Sign in
      </Link>
    );
  }
  return (
    <Button size="xl" variant="outline" className={className} onClick={onRetry}>
      <RotateCw aria-hidden /> Try again
    </Button>
  );
}

/** Shown in place of a screen whose check-ins couldn't load, saying why and what to do */
export function LoadFailed({
  problem,
  onRetry,
  className,
}: {
  problem: Problem;
  onRetry: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn("rounded-[22px] border border-border bg-card px-[22px] py-7 text-center", className)}
    >
      <p className="text-lg font-extrabold">{problemTitle(problem)}</p>
      <p className="mt-1 text-muted-foreground">{problemText(problem, "see your check-ins")}</p>
      <ProblemAction problem={problem} onRetry={onRetry} className="mt-5" />
    </div>
  );
}
