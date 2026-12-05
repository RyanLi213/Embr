/**
 * Everything the page shows as an example. Nothing here is real data or is
 * saved anywhere. The questions and answers use the same words as the web
 * app's check-in (apps/web/src/lib/check-in-questions.ts).
 */

export type DayColour = "good" | "okay" | "hard" | "flare";

export const COLOUR_NAMES: Record<DayColour, string> = {
  good: "Good",
  okay: "Okay",
  hard: "Hard",
  flare: "Flare",
};

export type ExampleQuestion = {
  /** Short name, shown beside the phone */
  title: string;
  question: string;
  answers: readonly string[];
  /** Which answer the example picks, counted from 0 */
  picked: number;
  help?: string;
};

/** One example check-in, played out in the phone as you scroll */
export const EXAMPLE_QUESTIONS: readonly ExampleQuestion[] = [
  {
    title: "Pain",
    question: "How is your pain today?",
    answers: ["Not there", "A whisper", "Noticeable", "Loud", "Overwhelming"],
    picked: 1,
  },
  {
    title: "Stiffness",
    question: "How stiff do you feel?",
    answers: ["Moving freely", "A little tight", "Stiff", "Very stiff", "Locked up"],
    picked: 1,
  },
  {
    title: "Energy",
    question: "How is your energy?",
    answers: ["Barely a flicker", "Low glow", "Steady flame", "Burning bright", "Fully lit"],
    picked: 1,
  },
  {
    title: "Mood",
    question: "How are your spirits?",
    answers: ["Heavy", "A bit grey", "Steady", "Light", "Glowing"],
    picked: 2,
  },
  {
    title: "Overall",
    question: "How was today overall?",
    answers: ["A tough one", "Rough edges", "Getting by", "A good day", "A great day"],
    picked: 2,
  },
  {
    title: "Flare",
    question: "Is today a flare day?",
    help: "A flare is when your symptoms are much worse than usual.",
    answers: ["Yes", "No"],
    picked: 1,
  },
];

export const EXAMPLE_NOTE = "Short walk after lunch. Hands sore by evening.";

/**
 * What those answers add up to, by the web app's colour rule: pain and
 * stiffness flipped, overall counted 1.5 times, 2.5 up to 3.5 is Okay.
 * (4 + 4 + 2 + 3 + 3 × 1.5) ÷ 5.5 = 3.18
 */
export const EXAMPLE_RESULT: { colour: DayColour; summary: string } = {
  colour: "okay",
  summary: "Pain was a whisper and your mood felt steady.",
};

/**
 * An example month, starting on a Monday. Days 10 to 14 are the hard stretch
 * that "Notice what changes" points at.
 */
export const EXAMPLE_MONTH: readonly DayColour[] = [
  "good", "good", "okay", "good", "okay", "good", "good",
  "okay", "okay", "hard", "hard", "flare", "flare", "hard",
  "okay", "okay", "good", "good", "okay", "good", "good",
  "good", "okay", "hard", "okay", "good", "good", "good",
  "okay", "good", "good",
];

/** The hard stretch, as days of the month (inclusive) */
export const HARD_STRETCH = { from: 10, to: 14 } as const;

export const HARD_STRETCH_NOTE = "Slept badly all week. Both hands swollen by Friday.";

export function countDays(days: readonly DayColour[]): Record<DayColour, number> {
  const counts: Record<DayColour, number> = { good: 0, okay: 0, hard: 0, flare: 0 };
  for (const day of days) counts[day] += 1;
  return counts;
}

export type ExampleDay = { day: string; colour: DayColour; note: string };

export const EXAMPLE_WEEK: readonly ExampleDay[] = [
  { day: "Monday", colour: "good", note: "Gardened for an hour." },
  { day: "Tuesday", colour: "okay", note: "Short walk after lunch." },
  { day: "Wednesday", colour: "hard", note: "Couldn’t open jars. Rested." },
  { day: "Thursday", colour: "flare", note: "Both hands swollen. Called the clinic." },
  { day: "Friday", colour: "hard", note: "Slept badly." },
  { day: "Saturday", colour: "okay", note: "Coffee with Sam." },
  { day: "Sunday", colour: "good", note: "Swam at the warm pool." },
];

/**
 * "Where Embr is going": ideas that aren't built yet. The first one's wording
 * waits on the team's research into a patterns model; it describes patterns,
 * not predictions (see notes.md, 2026-11-24).
 */
export const COMING_NEXT: readonly { title: string; text: string }[] = [
  {
    title: "Learn your patterns",
    text: "As your check-ins add up, Embr will show what tends to come before your harder days, like weather changes or poor sleep. Your patterns, to talk over with your doctor.",
  },
  {
    title: "Check in by voice",
    text: "Say how your day went instead of tapping, for days when your hands hurt.",
  },
  {
    title: "News that fits you",
    text: "New research, devices and products for your kind of arthritis, so you hear about what matters to you.",
  },
  {
    title: "A community that gets it",
    text: "Talk with people living with arthritis, share what helps, and know you’re not alone.",
  },
  {
    title: "Movement for the day you’re having",
    text: "Gentle exercise ideas that match your check-in, including warm-water pools near you.",
  },
];
