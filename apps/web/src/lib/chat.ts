import type { ApiChatEvent, ApiChatTurn } from "@embr/api-client";

import {
  type AboutYou,
  type Condition,
  conditionLabel,
  type Joint,
  JOINTS,
  labelsOf,
  type Topic,
  TOPICS,
} from "./about-you";
import { problemText } from "./problems";

/**
 * Ask Embr's rules and words, in one place, so every screen says the same
 * thing. The API never sends wording of its own: it says *which* reply (for
 * example `medical`), and the words come from here.
 */

/** The API's limits (`apps/api/src/embr_api/schemas/chat.py`) */
export const MAX_CHARACTERS = 1000;
export const MAX_TURNS = 10;
/** Questions each person may ask in any 24 hours (the API's `daily_question_limit`) */
export const DAILY_LIMIT = 30;

type EventOf<T extends ApiChatEvent["type"]> = Extract<ApiChatEvent, { type: T }>;

/** A page an answer came from */
export type Source = EventOf<"sources">["sources"][number];
/** Something new the person said about themselves, that Ask Embr offers to remember */
export type Suggestion = Omit<EventOf<"suggestion">, "type">;
/** Why Ask Embr gave a fixed reply instead of an answer */
export type FixedReason = EventOf<"fixed">["reason"];

/**
 * What went wrong asking a question:
 * - `ai`: the AI didn't answer (it's down, or the answer was cut off)
 * - `offline`: the browser is offline
 * - `unreachable`, `server`, `signed-out`: as everywhere else (`problems.ts`)
 */
export type ChatProblem = "ai" | "offline" | "unreachable" | "server" | "signed-out";

/** One thing on the chat page, in order */
export type Message = { id: string } & (
  | { kind: "question"; text: string }
  | { kind: "answer"; text: string; sources: Source[] }
  | { kind: "fixed"; reason: FixedReason; retryInHours: number | null }
  | { kind: "suggestion"; suggestion: Suggestion }
  | { kind: "problem"; problem: ChatProblem }
);

const FIXED: Record<Exclude<FixedReason, "limit">, string> = {
  not_in_guides:
    "I couldn’t find that in my trusted guides, so I’d rather not guess. Your doctor, nurse or pharmacist can help with this one.",
  medical:
    "I can’t help with medication, diagnosis or treatment decisions. Your doctor or pharmacist knows your situation and can help with that. I’m happy to share general information about living with arthritis.",
  emergency:
    "This could be urgent. If you have chest pain, trouble breathing or feel very unwell, call 911 or go to the nearest emergency department now. If a joint has suddenly become hot, red and very swollen, especially with a fever, get medical care today.",
  crisis:
    "I’m really sorry you’re going through this. You don’t have to face it alone. In Canada or the US, call or text 9-8-8 any time to talk to someone who can help. If you’re in danger right now, call 911.",
  off_topic:
    "I can only help with questions about living with arthritis. Try asking about exercise, sleep, or gadgets that make daily tasks easier.",
};

/** The words of a fixed reply. `retryInHours` only matters for `limit`. */
export function fixedText(reason: FixedReason, retryInHours: number | null): string {
  if (reason !== "limit") return FIXED[reason];
  const hours = retryInHours ?? 24;
  return `You’ve reached today’s limit of ${DAILY_LIMIT} questions. You can ask again in about ${hours} ${hours === 1 ? "hour" : "hours"}.`;
}

/** What went wrong, and what to do about it */
export function problemLine(problem: ChatProblem): string {
  switch (problem) {
    case "ai":
      return "Ask Embr isn’t answering right now. Please try again in a few minutes.";
    case "offline":
      return "You seem to be offline. Check your connection and try again.";
    default:
      return problemText(problem, "use Ask Embr");
  }
}

/**
 * The conversation as the API takes it: the person's questions, and what Ask
 * Embr said back (answers and fixed replies, in their own words). Suggestions
 * and problems aren't part of it. At most the last 10 turns, starting with the
 * person's, as the API requires.
 */
export function turnsToSend(messages: Message[]): ApiChatTurn[] {
  const turns: ApiChatTurn[] = [];
  for (const message of messages) {
    if (message.kind === "question") turns.push({ role: "user", content: message.text });
    if (message.kind === "answer") turns.push({ role: "assistant", content: message.text });
    if (message.kind === "fixed") {
      turns.push({ role: "assistant", content: fixedText(message.reason, message.retryInHours) });
    }
  }
  const last = turns.slice(-MAX_TURNS);
  while (last.length > 0 && last[0].role !== "user") last.shift();
  return last;
}

/** The person's kind of arthritis, in a few words: "RA", "OA", "RA and OA" or "arthritis" */
function conditionWords(condition: Condition | undefined): string {
  if (condition === "ra") return "RA";
  if (condition === "oa") return "OA";
  if (condition === "both") return "RA and OA";
  return "arthritis";
}

/** The first word of someone's name, or null without one */
function firstName(name: string | null): string | null {
  return name?.trim().split(/\s+/)[0] || null;
}

/** The hello at the top of a new chat */
export function greeting(name: string | null, aboutYou: AboutYou | null): string {
  const who = firstName(name) ?? "there";
  return `Hi ${who}. Ask me anything about living with ${conditionWords(aboutYou?.condition)}.`;
}

/** One starter question for each joint and topic. `kind` is "RA", "OA" or "arthritis". */
const QUESTIONS: Record<Joint | Topic, (kind: string) => string> = {
  hands_wrists: () => "What helps with stiff hands in the morning?",
  knees: () => "What exercises are good for sore knees?",
  hips: () => "How can I make walking easier with sore hips?",
  back_neck: () => "What helps with a stiff back or neck?",
  feet_ankles: () => "What shoes help with sore feet?",
  shoulders: () => "How can I ease sore shoulders?",
  elbows: () => "What helps with sore elbows?",
  gadgets_tools: () => "What gadgets make everyday tasks easier?",
  exercise_movement: () => "What kinds of exercise are good for arthritis?",
  research_news: (kind) => `What treatments are there for ${kind}?`,
  sleep_energy: () => "How can I sleep better with joint pain?",
  work_travel: () => "How can I manage arthritis at work?",
  mood_coping: () => "How can I cope with the stress of arthritis?",
};

const GENERAL: ((kind: string) => string)[] = [
  (kind) => `What is ${kind}?`,
  () => "How can I stay active with arthritis?",
  () => "What can I do during a flare?",
];

/**
 * Three questions to start with: one about the first joint they picked, one
 * about the first topic, then general ones, never the same twice.
 */
export function suggestedQuestions(aboutYou: AboutYou | null): string[] {
  const words = conditionWords(aboutYou?.condition);
  // "RA and OA" reads oddly in a question ("What is RA and OA?"), so it's "arthritis"
  const kind = words === "RA and OA" ? "arthritis" : words;
  const picks = [aboutYou?.joints[0], aboutYou?.topics[0]].filter((pick) => pick !== undefined);
  const questions = [...picks.map((pick) => QUESTIONS[pick](kind)), ...GENERAL.map((ask) => ask(kind))];
  return [...new Set(questions)].slice(0, 3);
}

/** The confirm line after the first-visit questions. Parts with nothing picked are left out. */
export function rememberText(answers: AboutYou): string {
  const parts = [
    conditionLabel(answers.condition, { onCard: true }),
    labelsOf(answers.joints, JOINTS).join(", "),
    labelsOf(answers.topics, TOPICS).join(", "),
  ].filter(Boolean);
  return `Here’s what I’ll remember: ${parts.join(" · ")}.`;
}

/** The offer to remember something the person just mentioned */
export function suggestionText(suggestion: Suggestion): string {
  const parts: string[] = [];
  if (suggestion.condition) parts.push(`Change to: ${conditionLabel(suggestion.condition, { onCard: true })}`);
  const added = [...labelsOf(suggestion.joints, JOINTS), ...labelsOf(suggestion.topics, TOPICS)];
  if (added.length > 0) parts.push(`Add: ${added.join(", ")}`);
  return `Want me to remember this? ${parts.join(". ")}.`;
}

/** The saved answers with a suggestion taken in: a new condition replaces the old one; joints and topics are added */
export function withSuggestion(saved: AboutYou, suggestion: Suggestion): AboutYou {
  const joints = new Set<string>([...saved.joints, ...suggestion.joints]);
  const topics = new Set<string>([...saved.topics, ...suggestion.topics]);
  return {
    condition: suggestion.condition ?? saved.condition,
    joints: JOINTS.map((joint) => joint.value).filter((joint) => joints.has(joint)),
    topics: TOPICS.map((topic) => topic.value).filter((topic) => topics.has(topic)),
  };
}

/** The small line under the box once 5 or fewer questions are left, or null */
export function leftText(left: number | null): string | null {
  if (left === null || left > 5) return null;
  return `${left} ${left === 1 ? "question" : "questions"} left today`;
}

/**
 * Whether a message is over the API's limit. JavaScript counts an emoji as 2
 * characters where the API counts 1, so this stops at or before the API's limit.
 */
export function isTooLong(text: string): boolean {
  return text.length > MAX_CHARACTERS;
}
