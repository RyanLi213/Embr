import { LoadFailed } from "@/components/check-in/load-failed";
import { Bar, LoadingOutline } from "@/components/loading/loading-outline";
import { reloadPage } from "@/lib/reload-page";
import { useStartProblem } from "@/lib/start-watch";

/**
 * A whole page that can't show anything until we know who is signed in: grey
 * shapes while Clerk starts, then what went wrong if it never does.
 */
export function WaitForAccount() {
  const problem = useStartProblem();

  return (
    <div className="grid min-h-[calc(100vh-76px)] place-items-center px-[18px] py-10 md:min-h-screen">
      {problem ? (
        <LoadFailed problem={problem} onRetry={reloadPage} className="w-full max-w-[560px]" />
      ) : (
        <LoadingOutline label="Loading" className="flex w-full max-w-[560px] flex-col items-center">
          <Bar className="size-[130px] md:size-[150px]" />
          <Bar className="mt-6 h-3 w-40" />
          <Bar className="mt-4 h-10 w-4/5 rounded-xl" />
          <Bar className="mt-4 h-4 w-full" />
          <Bar className="mt-2 h-4 w-3/4" />
          <Bar className="mt-7 h-14 w-56" />
        </LoadingOutline>
      )}
    </div>
  );
}
