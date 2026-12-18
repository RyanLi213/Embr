import { describe, expect, it } from "vitest";

import {
  fixedText,
  greeting,
  isTooLong,
  leftText,
  type Message,
  problemLine,
  rememberText,
  suggestedQuestions,
  suggestionText,
  turnsToSend,
  withSuggestion,
} from "./chat";

describe("fixedText", () => {
  it.each([
    [
      "not_in_guides",
      "I couldn’t find that in my trusted guides, so I’d rather not guess. Your doctor, nurse or pharmacist can help with this one.",
    ],
    [
      "medical",
      "I can’t help with medication, diagnosis or treatment decisions. Your doctor or pharmacist knows your situation and can help with that. I’m happy to share general information about living with arthritis.",
    ],
    [
      "emergency",
      "This could be urgent. If you have chest pain, trouble breathing or feel very unwell, call 911 or go to the nearest emergency department now. If a joint has suddenly become hot, red and very swollen, especially with a fever, get medical care today.",
    ],
    [
      "crisis",
      "I’m really sorry you’re going through this. You don’t have to face it alone. In Canada or the US, call or text 9-8-8 any time to talk to someone who can help. If you’re in danger right now, call 911.",
    ],
    [
      "off_topic",
      "I can only help with questions about living with arthritis. Try asking about exercise, sleep, or gadgets that make daily tasks easier.",
    ],
  ] as const)("gives the spec's words for %s", (reason, words) => {
    expect(fixedText(reason, null)).toBe(words);
  });

  it("says about how many hours until the limit lifts", () => {
    expect(fixedText("limit", 5)).toBe(
      "You’ve reached today’s limit of 30 questions. You can ask again in about 5 hours.",
    );
    expect(fixedText("limit", 1)).toBe(
      "You’ve reached today’s limit of 30 questions. You can ask again in about 1 hour.",
    );
  });
});

describe("problemLine", () => {
  it.each([
    ["ai", "Ask Embr isn’t answering right now. Please try again in a few minutes."],
    ["offline", "You seem to be offline. Check your connection and try again."],
    ["unreachable", "Couldn’t reach Embr. Check your internet connection, then try again."],
    ["server", "Something went wrong on our side. Try again in a moment."],
    ["signed-out", "Your sign-in has expired. Sign in again to use Ask Embr."],
  ] as const)("says what went wrong for %s", (problem, words) => {
    expect(problemLine(problem)).toBe(words);
  });
});

describe("turnsToSend", () => {
  it("sends questions as the person's and replies as Ask Embr's, leaving out the rest", () => {
    const messages: Message[] = [
      { id: "1", kind: "question", text: "What helps stiff hands?" },
      { id: "2", kind: "answer", text: "Warm water helps.", sources: [] },
      { id: "3", kind: "suggestion", suggestion: { condition: null, joints: ["hands_wrists"], topics: [] } },
      { id: "4", kind: "question", text: "Should I stop my pills?" },
      { id: "5", kind: "fixed", reason: "off_topic", retryInHours: null },
      { id: "6", kind: "question", text: "And my knees?" },
      { id: "7", kind: "problem", problem: "ai" },
    ];

    expect(turnsToSend(messages)).toEqual([
      { role: "user", content: "What helps stiff hands?" },
      { role: "assistant", content: "Warm water helps." },
      { role: "user", content: "Should I stop my pills?" },
      {
        role: "assistant",
        content:
          "I can only help with questions about living with arthritis. Try asking about exercise, sleep, or gadgets that make daily tasks easier.",
      },
      { role: "user", content: "And my knees?" },
    ]);
  });

  it("sends only the last 10 turns, dropping a reply left first by the cut", () => {
    // q1 a1 … q6 a6 q7 is 13 turns. The last 10 start with a2, which is dropped: 9 are sent
    const messages: Message[] = [];
    for (let n = 1; n <= 6; n++) {
      messages.push({ id: `q${n}`, kind: "question", text: `q${n}` });
      messages.push({ id: `a${n}`, kind: "answer", text: `a${n}`, sources: [] });
    }
    messages.push({ id: "q7", kind: "question", text: "q7" });

    expect(turnsToSend(messages).map((turn) => turn.content)).toEqual([
      "q3", "a3", "q4", "a4", "q5", "a5", "q6", "a6", "q7",
    ]);
  });

  it("sends all 10 when the cut starts with the person's", () => {
    // q1 failed (no reply), so q1 and q2 sit together: q0 a0 q1 q2 a2 … q5 a5 q6 is 12 turns
    const messages: Message[] = [
      { id: "q0", kind: "question", text: "q0" },
      { id: "a0", kind: "answer", text: "a0", sources: [] },
      { id: "q1", kind: "question", text: "q1" },
      { id: "p1", kind: "problem", problem: "server" },
    ];
    for (let n = 2; n <= 5; n++) {
      messages.push({ id: `q${n}`, kind: "question", text: `q${n}` });
      messages.push({ id: `a${n}`, kind: "answer", text: `a${n}`, sources: [] });
    }
    messages.push({ id: "q6", kind: "question", text: "q6" });

    expect(turnsToSend(messages).map((turn) => turn.content)).toEqual([
      "q1", "q2", "a2", "q3", "a3", "q4", "a4", "q5", "a5", "q6",
    ]);
  });
});

describe("greeting", () => {
  it("greets by first name, with their kind of arthritis", () => {
    expect(greeting("Ryan Li", { condition: "oa", joints: [], topics: [] })).toBe(
      "Hi Ryan. Ask me anything about living with OA.",
    );
    expect(greeting("Sam", { condition: "ra", joints: [], topics: [] })).toBe(
      "Hi Sam. Ask me anything about living with RA.",
    );
    expect(greeting("Sam", { condition: "both", joints: [], topics: [] })).toBe(
      "Hi Sam. Ask me anything about living with RA and OA.",
    );
  });

  it("says arthritis when the kind isn't known, and 'there' without a name", () => {
    expect(greeting(null, null)).toBe("Hi there. Ask me anything about living with arthritis.");
    expect(greeting("  ", { condition: "not_sure", joints: [], topics: [] })).toBe(
      "Hi there. Ask me anything about living with arthritis.",
    );
    expect(greeting("Sam", { condition: "other", joints: [], topics: [] })).toBe(
      "Hi Sam. Ask me anything about living with arthritis.",
    );
  });
});

describe("suggestedQuestions", () => {
  it("asks about the first joint and topic picked, then a general question", () => {
    expect(
      suggestedQuestions({ condition: "oa", joints: ["knees", "hips"], topics: ["sleep_energy", "mood_coping"] }),
    ).toEqual([
      "What exercises are good for sore knees?",
      "How can I sleep better with joint pain?",
      "What is OA?",
    ]);
  });

  it("fills up with general questions when nothing is picked", () => {
    expect(suggestedQuestions({ condition: "ra", joints: [], topics: [] })).toEqual([
      "What is RA?",
      "How can I stay active with arthritis?",
      "What can I do during a flare?",
    ]);
    expect(suggestedQuestions(null)).toEqual([
      "What is arthritis?",
      "How can I stay active with arthritis?",
      "What can I do during a flare?",
    ]);
  });

  it("says arthritis for both kinds", () => {
    expect(suggestedQuestions({ condition: "both", joints: ["hands_wrists"], topics: ["research_news"] })).toEqual([
      "What helps with stiff hands in the morning?",
      "What treatments are there for arthritis?",
      "What is arthritis?",
    ]);
  });

  it("never asks the same thing twice", () => {
    // Research news asks about treatments; nothing else repeats with the general list
    const questions = suggestedQuestions({ condition: "oa", joints: ["elbows"], topics: ["exercise_movement"] });
    expect(questions).toEqual([
      "What helps with sore elbows?",
      "What kinds of exercise are good for arthritis?",
      "What is OA?",
    ]);
    expect(new Set(questions).size).toBe(3);
  });
});

describe("rememberText", () => {
  it("lists everything picked", () => {
    expect(rememberText({ condition: "both", joints: ["knees", "hips"], topics: ["gadgets_tools"] })).toBe(
      "Here’s what I’ll remember: Both RA and OA · Knees, Hips · Gadgets and tools.",
    );
  });

  it("leaves out what wasn't picked", () => {
    expect(rememberText({ condition: "oa", joints: [], topics: [] })).toBe(
      "Here’s what I’ll remember: Osteoarthritis (OA).",
    );
    expect(rememberText({ condition: "ra", joints: [], topics: ["work_travel"] })).toBe(
      "Here’s what I’ll remember: Rheumatoid arthritis (RA) · Work and travel.",
    );
  });
});

describe("suggestionText", () => {
  it("offers to add joints and topics", () => {
    expect(suggestionText({ condition: null, joints: ["knees"], topics: ["sleep_energy"] })).toBe(
      "Want me to remember this? Add: Knees, Sleep and energy.",
    );
  });

  it("offers to change the kind of arthritis", () => {
    expect(suggestionText({ condition: "oa", joints: [], topics: [] })).toBe(
      "Want me to remember this? Change to: Osteoarthritis (OA).",
    );
  });

  it("offers both at once", () => {
    expect(suggestionText({ condition: "both", joints: ["knees"], topics: [] })).toBe(
      "Want me to remember this? Change to: Both RA and OA. Add: Knees.",
    );
  });
});

describe("withSuggestion", () => {
  it("adds joints and topics in the lists' order, without repeats", () => {
    expect(
      withSuggestion(
        { condition: "ra", joints: ["hips"], topics: ["sleep_energy"] },
        { condition: null, joints: ["hands_wrists", "hips"], topics: ["gadgets_tools"] },
      ),
    ).toEqual({ condition: "ra", joints: ["hands_wrists", "hips"], topics: ["gadgets_tools", "sleep_energy"] });
  });

  it("changes the kind of arthritis only when one is suggested", () => {
    expect(
      withSuggestion({ condition: "not_sure", joints: [], topics: [] }, { condition: "oa", joints: [], topics: [] }),
    ).toEqual({ condition: "oa", joints: [], topics: [] });
  });
});

describe("leftText", () => {
  it("only speaks up at 5 or fewer", () => {
    expect(leftText(null)).toBeNull();
    expect(leftText(6)).toBeNull();
    expect(leftText(5)).toBe("5 questions left today");
    expect(leftText(1)).toBe("1 question left today");
    expect(leftText(0)).toBe("0 questions left today");
  });
});

describe("isTooLong", () => {
  it("allows 1,000 characters, not 1,001", () => {
    expect(isTooLong("a".repeat(1000))).toBe(false);
    expect(isTooLong("a".repeat(1001))).toBe(true);
  });

  it("counts an emoji as 2, so it stops at or before the API's limit", () => {
    // The API counts each emoji once, so 500 emoji are well within its 1,000
    expect(isTooLong("😀".repeat(500))).toBe(false);
    expect(isTooLong("😀".repeat(501))).toBe(true);
  });
});
