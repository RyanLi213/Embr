import { Bar, LoadingOutline } from "@/components/loading/loading-outline";

/** The calendar's shape while its check-ins load: the month, its days, and the day's details beside it */
export function CalendarOutline() {
  return (
    <LoadingOutline className="grid items-start gap-[22px] xl:grid-cols-[minmax(0,1.6fr)_minmax(270px,0.75fr)]">
      <div className="rounded-[22px] border border-border bg-card px-2.5 py-[17px] md:p-7">
        <div className="mb-[22px] flex items-center justify-between px-1.5 md:px-0">
          <Bar className="size-12" />
          <Bar className="h-7 w-44 rounded-xl" />
          <Bar className="size-12" />
        </div>
        <div className="grid grid-cols-7 gap-[3px] md:gap-[7px]">
          {Array.from({ length: 35 }, (_, i) => (
            <Bar key={i} className="aspect-square min-h-[43px] rounded-[10px] md:min-h-12 md:rounded-[14px]" />
          ))}
        </div>
        <Bar className="mx-auto mt-[22px] h-4 w-2/3" />
      </div>
      <div className="rounded-[22px] border border-border bg-card px-[22px] py-7 md:px-[27px] md:py-[30px]">
        <Bar className="h-3 w-24" />
        <Bar className="mt-3 h-7 w-3/4 rounded-xl" />
        <Bar className="mt-4 h-4 w-full" />
        <Bar className="mt-2 h-4 w-5/6" />
        <Bar className="mt-6 h-12 w-44" />
      </div>
    </LoadingOutline>
  );
}
