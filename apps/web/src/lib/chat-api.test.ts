import type { ApiChatEvent } from "@embr/api-client";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { ANSWER_EVENTS, API_URL, chatReply, server, sse, streamOf } from "@/test/server";

import { askEmbr, ChatCutOffError, readEvents } from "./chat-api";
import { CheckInsError } from "./problems";

const CHAT = `${API_URL}/v1/chat`;
const TURNS = [{ role: "user" as const, content: "What helps stiff hands?" }];

/** Everything a generator gives, then what it threw (or null) */
async function drain<T>(events: AsyncGenerator<T>): Promise<{ got: T[]; threw: unknown }> {
  const got: T[] = [];
  try {
    for await (const event of events) got.push(event);
  } catch (error) {
    return { got, threw: error };
  }
  return { got, threw: null };
}

describe("readEvents", () => {
  it("reads every event in a piece", async () => {
    const { got } = await drain(readEvents(streamOf(['data: {"a":1}\n\ndata: {"b":2}\n\n'])));

    expect(got).toEqual([{ a: 1 }, { b: 2 }]);
  });

  it("puts events split across pieces back together, even inside a character", async () => {
    // "·" is two bytes (0xC2 0xB7); the cut falls between them
    const bytes = new TextEncoder().encode('data: {"title":"A · B"}\n\n');
    const cut = bytes.indexOf(0xb7);
    const pieces = [bytes.slice(0, 5), bytes.slice(5, cut), bytes.slice(cut)];

    const { got } = await drain(readEvents(streamOf(pieces)));

    expect(got).toEqual([{ title: "A · B" }]);
  });

  it("skips keep-alive comments", async () => {
    const { got } = await drain(readEvents(streamOf([": ping\n\n", 'data: {"a":1}\n\n', ": ping\n\n"])));

    expect(got).toEqual([{ a: 1 }]);
  });

  it("reads Windows-style line endings", async () => {
    const { got } = await drain(readEvents(streamOf(['data: {"a":1}\r\n\r\ndata: {"b":2}\r\n\r\n'])));

    expect(got).toEqual([{ a: 1 }, { b: 2 }]);
  });

  it("joins an event's data lines, the way the standard says", async () => {
    const { got } = await drain(readEvents(streamOf(['data: {"a":\ndata: 1}\n\n'])));

    expect(got).toEqual([{ a: 1 }]);
  });
});

describe("askEmbr", () => {
  it("sends the conversation with the sign-in token, and gives each event in order", async () => {
    const received: { token: string | null; body: unknown }[] = [];
    server.use(
      http.post(CHAT, async ({ request }) => {
        received.push({ token: request.headers.get("Authorization"), body: await request.json() });
        return chatReply(ANSWER_EVENTS);
      }),
    );

    const { got, threw } = await drain(askEmbr("test-token", TURNS));

    expect(received).toEqual([{ token: "Bearer test-token", body: { messages: TURNS } }]);
    expect(got).toEqual(ANSWER_EVENTS);
    expect(threw).toBeNull();
  });

  it("gives the events that came, then says the reply was cut off when `done` never comes", async () => {
    const events: ApiChatEvent[] = [
      { type: "remaining", left: 29 },
      { type: "text", text: "Warm water" },
    ];
    server.use(http.post(CHAT, () => chatReply(events)));

    const { got, threw } = await drain(askEmbr("test-token", TURNS));

    expect(got).toEqual(events);
    expect(threw).toBeInstanceOf(ChatCutOffError);
  });

  it("says the reply was cut off when the connection drops partway", async () => {
    const stream = streamOf([sse({ type: "remaining", left: 29 })], new TypeError("network lost"));
    server.use(http.post(CHAT, () => new HttpResponse(stream, { headers: { "Content-Type": "text/event-stream" } })));

    const { got, threw } = await drain(askEmbr("test-token", TURNS));

    expect(got).toEqual([{ type: "remaining", left: 29 }]);
    expect(threw).toBeInstanceOf(ChatCutOffError);
  });

  it.each([
    ["a line that isn't JSON", "data: not json\n\n"],
    ["an event it doesn't know", 'data: {"type":"surprise"}\n\n'],
    ["an event in the wrong shape", 'data: {"type":"remaining","left":"many"}\n\n'],
  ])("says the reply was cut off on %s", async (_, line) => {
    server.use(
      http.post(CHAT, () => new HttpResponse(streamOf([line, sse({ type: "done" })]), { status: 200 })),
    );

    const { got, threw } = await drain(askEmbr("test-token", TURNS));

    expect(got).toEqual([]);
    expect(threw).toBeInstanceOf(ChatCutOffError);
  });

  it.each([
    [401, "signed-out"],
    [422, "server"],
    [500, "server"],
  ] as const)("turns a %i answer into a %s problem", async (status, problem) => {
    server.use(http.post(CHAT, () => HttpResponse.json({ detail: "no" }, { status })));

    const { threw } = await drain(askEmbr("test-token", TURNS));

    expect(threw).toBeInstanceOf(CheckInsError);
    expect((threw as CheckInsError).problem).toBe(problem);
  });

  it("says Embr can't be reached when there's no answer at all", async () => {
    server.use(http.post(CHAT, () => HttpResponse.error()));

    const { threw } = await drain(askEmbr("test-token", TURNS));

    expect((threw as CheckInsError).problem).toBe("unreachable");
  });
});
