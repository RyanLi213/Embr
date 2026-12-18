import { z } from "zod";

/**
 * What someone can tell Ask Embr about themselves. Every answer is picked from
 * a fixed list (never typed), and the lists match the API's
 * (`apps/api/src/embr_api/models/about_you.py`), in the order screens show them.
 */

export const CONDITIONS = [
  { value: "ra", label: "Rheumatoid arthritis (RA)" },
  { value: "oa", label: "Osteoarthritis (OA)" },
  { value: "both", label: "Both" },
  { value: "other", label: "Another kind" },
  { value: "not_sure", label: "Not sure" },
] as const;

export const JOINTS = [
  { value: "hands_wrists", label: "Hands and wrists" },
  { value: "knees", label: "Knees" },
  { value: "hips", label: "Hips" },
  { value: "back_neck", label: "Back and neck" },
  { value: "feet_ankles", label: "Feet and ankles" },
  { value: "shoulders", label: "Shoulders" },
  { value: "elbows", label: "Elbows" },
] as const;

export const TOPICS = [
  { value: "gadgets_tools", label: "Gadgets and tools" },
  { value: "exercise_movement", label: "Exercise and movement" },
  { value: "research_news", label: "Research news" },
  { value: "sleep_energy", label: "Sleep and energy" },
  { value: "work_travel", label: "Work and travel" },
  { value: "mood_coping", label: "Mood and coping" },
] as const;

type Choice = { readonly value: string; readonly label: string };
type ValueOf<List extends readonly Choice[]> = List[number]["value"];

export type Condition = ValueOf<typeof CONDITIONS>;
export type Joint = ValueOf<typeof JOINTS>;
export type Topic = ValueOf<typeof TOPICS>;

function valuesOf<const List extends readonly Choice[]>(list: List) {
  return list.map((choice) => choice.value) as [ValueOf<List>, ...ValueOf<List>[]];
}

/** Any number of picks from one list (maybe none), each once, put in the list's order */
function picksFrom<const List extends readonly Choice[]>(list: List) {
  const order = valuesOf(list);
  return z
    .array(z.enum(order))
    .refine((picks) => new Set(picks).size === picks.length, "Each answer can only be picked once")
    .transform((picks) => [...picks].sort((a, b) => order.indexOf(a) - order.indexOf(b)));
}

/** The rules for what can be saved: the same as the API's */
export const aboutYouSchema = z.object({
  /** Which arthritis they have (exactly one) */
  condition: z.enum(valuesOf(CONDITIONS)),
  /** The joints that bother them most */
  joints: picksFrom(JOINTS),
  /** What they'd like to hear about */
  topics: picksFrom(TOPICS),
});

/** Someone's answers (the type comes from the rules above, so they always match) */
export type AboutYou = z.infer<typeof aboutYouSchema>;

/**
 * The words for a kind of arthritis. On the card, with no question above it,
 * "Both" is spelled out as "Both RA and OA".
 */
export function conditionLabel(value: Condition, { onCard }: { onCard: boolean }): string {
  if (value === "both" && onCard) return "Both RA and OA";
  return CONDITIONS.find((choice) => choice.value === value)?.label ?? value;
}

/** The labels of the picked values, in the list's order */
export function labelsOf(values: readonly string[], list: readonly Choice[]): string[] {
  return list.filter((choice) => values.includes(choice.value)).map((choice) => choice.label);
}
