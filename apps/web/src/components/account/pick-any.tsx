import { Check } from "lucide-react";

import { ANSWER_BUTTON } from "@/components/check-in/answer-options";
import { cn } from "@/lib/utils";

type PickAnyProps<T extends string> = {
  /** The id of the heading that asks the question */
  labelledBy: string;
  options: readonly { value: T; label: string }[];
  /** What's picked so far (maybe nothing) */
  value: readonly T[];
  onChange: (value: T[]) => void;
};

/**
 * Big answer buttons where any number can be picked, looking like the check-in's
 * (`AnswerOptions`), with a tick on each one picked. Underneath they are real
 * checkboxes, so keyboards (space) and screen readers work as people expect.
 */
export function PickAny<T extends string>({ labelledBy, options, value, onChange }: PickAnyProps<T>) {
  function toggle(picked: T) {
    onChange(value.includes(picked) ? value.filter((item) => item !== picked) : [...value, picked]);
  }

  return (
    <div role="group" aria-labelledby={labelledBy} className="grid gap-2.5 sm:grid-cols-2">
      {options.map((option) => (
        <label key={option.value} className={cn(ANSWER_BUTTON, "group gap-2")}>
          <input
            type="checkbox"
            className="sr-only"
            checked={value.includes(option.value)}
            onChange={() => toggle(option.value)}
          />
          <Check aria-hidden strokeWidth={3} className="hidden size-[18px] shrink-0 group-has-checked:block" />
          {option.label}
        </label>
      ))}
    </div>
  );
}
