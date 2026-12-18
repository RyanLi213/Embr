import type { ApiChatEvent } from "@embr/api-client";
import { act, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { signInAs } from "@/test/clerk";
import { renderHookInApp } from "@/test/render";
import { ANSWER_EVENTS, API_URL, chatReply, openChatReply, server } from "@/test/server";

import { useAskEmbr } from "./use-ask-embr";

const CHAT = `${API_URL}/v1/chat`;

/** Answers every question with `reply()`, and remembers the turns each one sent */
function listen(reply: () => Response) {
  const sent: unknown[] = [];
  server.use(
    http.post(CHAT, async ({ request }) => {
      sent.push(((await request.json()) as { messages: unknown }).messages);
      return reply();
    }),
  );
  return sent;
}

/** What's on the page, in short: each message's kind and words */
function shown(messages: ReturnType<typeof useAskEmbr>["messages"]) {
  return messages.map((message) => {
    switch (message.kind) {
      case "question":
      case "answer":
        return `${message.kind}: ${message.text}`;
      case "fixed":
        return `fixed: ${message.reason}`;
      case "problem":
        return `problem: ${message.problem}`;
      case "suggestion":
        return `suggestion: ${message.suggestion.joints.join(",")}`;
    }
  });
}

function setUp() {
  signInAs();
  return renderHookInApp(() => useAskEmbr());
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("asking a question", () => {
  it("shows the question, thinks, then writes the answer as it arrives", async () => {
    const reply = openChatReply();
    listen(reply.response);
    const { result } = setUp();

    act(() => result.current.ask("  What helps stiff hands?  "));

    expect(shown(result.current.messages)).toEqual(["question: What helps stiff hands?"]);
    expect(result.current.busy).toBe("thinking");
    expect(result.current.announcement).toBe("Looking through trusted guides…");

    act(() => reply.send({ type: "remaining", left: 4 }));
    await waitFor(() => expect(result.current.left).toBe(4));
    expect(result.current.busy).toBe("thinking");

    act(() => reply.send({ type: "text", text: "Warm water " }));
    await waitFor(() => expect(result.current.busy).toBe("answering"));
    act(() => reply.send({ type: "text", text: "helps." }));
    await waitFor(() =>
      expect(shown(result.current.messages)).toEqual(["question: What helps stiff hands?", "answer: Warm water helps."]),
    );
    // Screen readers aren't read each piece; the thinking line stays until the end
    expect(result.current.announcement).toBe("Looking through trusted guides…");

    const sources = [{ title: "Hands", source: "NIAMS", url: "https://example.org/hands" }];
    act(() => {
      reply.send({ type: "sources", sources });
      reply.send({ type: "suggestion", condition: null, joints: ["hands_wrists"], topics: [] });
      reply.send({ type: "done" });
      reply.end();
    });

    await waitFor(() => expect(result.current.busy).toBeNull());
    expect(shown(result.current.messages)).toEqual([
      "question: What helps stiff hands?",
      "answer: Warm water helps.",
      "suggestion: hands_wrists",
    ]);
    expect(result.current.messages[1]).toMatchObject({ kind: "answer", sources });
    expect(result.current.announcement).toBe("Warm water helps.");
  });

  it("shows a fixed reply, and reads it out", async () => {
    listen(() => chatReply([{ type: "remaining", left: 20 }, { type: "fixed", reason: "medical" }, { type: "done" }]));
    const { result } = setUp();

    act(() => result.current.ask("Should I stop my pills?"));

    await waitFor(() => expect(result.current.busy).toBeNull());
    expect(result.current.messages[1]).toMatchObject({ kind: "fixed", reason: "medical", retryInHours: null });
    expect(result.current.announcement).toMatch(/^I can’t help with medication/);
    expect(result.current.limitReached).toBe(false);
  });

  it("knows when the day's limit is reached", async () => {
    listen(() =>
      chatReply([{ type: "remaining", left: 0 }, { type: "fixed", reason: "limit", retry_in_hours: 3 }, { type: "done" }]),
    );
    const { result } = setUp();

    act(() => result.current.ask("One more?"));

    await waitFor(() => expect(result.current.limitReached).toBe(true));
    expect(result.current.messages[1]).toMatchObject({ kind: "fixed", reason: "limit", retryInHours: 3 });
  });

  it("sends the conversation so far with each new question", async () => {
    const sent = listen(() => chatReply(ANSWER_EVENTS));
    const { result } = setUp();

    act(() => result.current.ask("First?"));
    await waitFor(() => expect(result.current.busy).toBeNull());
    act(() => result.current.ask("Second?"));
    await waitFor(() => expect(sent).toHaveLength(2));

    expect(sent[1]).toEqual([
      { role: "user", content: "First?" },
      { role: "assistant", content: "From the guides: Warm water helps." },
      { role: "user", content: "Second?" },
    ]);
  });

  it("sends one request when asked twice before the reply (Review Focus 4)", async () => {
    const sent = listen(() => chatReply(ANSWER_EVENTS));
    const { result } = setUp();

    act(() => {
      result.current.ask("Once?");
      result.current.ask("Twice?");
    });

    await waitFor(() => expect(result.current.busy).toBeNull());
    expect(sent).toHaveLength(1);
    expect(shown(result.current.messages)[0]).toBe("question: Once?");
  });
});

describe("when it goes wrong", () => {
  const halfThenError: ApiChatEvent[] = [
    { type: "remaining", left: 10 },
    { type: "text", text: "Warm wa" },
    { type: "error", code: "ai_unavailable" },
    { type: "done" },
  ];

  it("removes a half-written answer when the AI fails partway", async () => {
    listen(() => chatReply(halfThenError));
    const { result } = setUp();

    act(() => result.current.ask("What helps?"));

    await waitFor(() => expect(result.current.busy).toBeNull());
    expect(shown(result.current.messages)).toEqual(["question: What helps?", "problem: ai"]);
    expect(result.current.announcement).toBe("Ask Embr isn’t answering right now. Please try again in a few minutes.");
  });

  it("treats a reply cut off before `done` the same way (Review Focus 1)", async () => {
    listen(() =>
      chatReply([
        { type: "remaining", left: 10 },
        { type: "text", text: "Warm wa" },
      ]),
    );
    const { result } = setUp();

    act(() => result.current.ask("What helps?"));

    await waitFor(() => expect(result.current.busy).toBeNull());
    expect(shown(result.current.messages)).toEqual(["question: What helps?", "problem: ai"]);
  });

  it("asks the same question once more on Try again, without showing it twice (Review Focus 1)", async () => {
    let first = true;
    const sent = listen(() => {
      const reply = first ? chatReply(halfThenError) : chatReply(ANSWER_EVENTS);
      first = false;
      return reply;
    });
    const { result } = setUp();
    act(() => result.current.ask("What helps?"));
    await waitFor(() => expect(shown(result.current.messages)).toContain("problem: ai"));

    act(() => result.current.retry());

    await waitFor(() => expect(result.current.busy).toBeNull());
    expect(shown(result.current.messages)).toEqual([
      "question: What helps?",
      "answer: From the guides: Warm water helps.",
    ]);
    expect(sent).toEqual([[{ role: "user", content: "What helps?" }], [{ role: "user", content: "What helps?" }]]);
  });

  it.each([
    ["an expired sign-in", () => HttpResponse.json({}, { status: 401 }), "signed-out"],
    ["an error on our side", () => HttpResponse.json({}, { status: 500 }), "server"],
    ["no answer at all", () => HttpResponse.error(), "unreachable"],
  ] as const)("says what went wrong on %s", async (_, reply, problem) => {
    listen(reply);
    const { result } = setUp();

    act(() => result.current.ask("What helps?"));

    await waitFor(() => expect(shown(result.current.messages)).toContain(`problem: ${problem}`));
  });

  it("says the browser is offline when it is", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    listen(() => HttpResponse.error());
    const { result } = setUp();

    act(() => result.current.ask("What helps?"));

    await waitFor(() => expect(shown(result.current.messages)).toContain("problem: offline"));
  });
});

describe("stopping", () => {
  it("New chat stops the answer being written and clears the page, without an error (Review Focus 2)", async () => {
    const reply = openChatReply();
    listen(reply.response);
    const { result } = setUp();
    act(() => result.current.ask("What helps?"));
    act(() => {
      reply.send({ type: "remaining", left: 7 });
      reply.send({ type: "text", text: "Warm" });
    });
    await waitFor(() => expect(result.current.busy).toBe("answering"));

    act(() => result.current.newChat());

    expect(result.current.messages).toEqual([]);
    expect(result.current.busy).toBeNull();
    // Give the stopped request time to fail, if it were going to show anything
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(result.current.messages).toEqual([]);
    expect(result.current.left).toBe(7);
  });

  it("stops quietly when the page closes mid-answer (Review Focus 2)", async () => {
    const errors = vi.spyOn(console, "error");
    let aborted = false;
    const reply = openChatReply();
    server.use(
      http.post(CHAT, ({ request }) => {
        request.signal.addEventListener("abort", () => (aborted = true));
        return reply.response();
      }),
    );
    const { result, unmount } = setUp();
    act(() => result.current.ask("What helps?"));
    act(() => reply.send({ type: "text", text: "Warm" }));
    await waitFor(() => expect(result.current.busy).toBe("answering"));

    unmount();

    await waitFor(() => expect(aborted).toBe(true));
    expect(errors).not.toHaveBeenCalled();
  });

  it("dismiss removes one message", async () => {
    listen(() => chatReply(ANSWER_EVENTS));
    const { result } = setUp();
    act(() => result.current.ask("What helps?"));
    await waitFor(() => expect(result.current.busy).toBeNull());

    act(() => result.current.dismiss(result.current.messages[0].id));

    expect(shown(result.current.messages)).toEqual(["answer: From the guides: Warm water helps."]);
  });
});
