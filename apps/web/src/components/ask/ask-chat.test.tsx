import type { ApiChatEvent } from "@embr/api-client";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { AboutYou } from "@/lib/about-you";
import { signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import {
  ANSWER_EVENTS,
  API_URL,
  apiAboutYou,
  apiNewsCard,
  chatReply,
  openChatReply,
  server,
} from "@/test/server";

import { AskChat } from "./ask-chat";

const CHAT = `${API_URL}/v1/chat`;
const ABOUT_YOU = `${API_URL}/v1/me/about-you`;
const NEWS = `${API_URL}/v1/news/for-you`;
const SAVED_LINE = "Saved. You can change or delete this on your Profile page any time.";
const AI_DOWN = "Ask Embr isn’t answering right now. Please try again in a few minutes.";

const oa: AboutYou = { condition: "oa", joints: ["knees"], topics: ["sleep_energy"] };

function setUp(aboutYou: AboutYou | null = oa, fullName: string | null = "Alex Example") {
  signInAs({ fullName });
  return renderInApp(<AskChat aboutYou={aboutYou} />);
}

/** Every question gets this reply */
function replyWith(events: ApiChatEvent[]) {
  server.use(http.post(CHAT, () => chatReply(events)));
}

function ask(question: string) {
  fireEvent.change(screen.getByRole("textbox", { name: "Your question" }), { target: { value: question } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

const conversation = () => screen.getByRole("list", { name: "Conversation" });
/** A reply shown in the conversation (the hidden status line for screen readers repeats it on purpose) */
const findShown = async (words: string | RegExp) => within(await screen.findByRole("list", { name: "Conversation" })).findByText(words);

describe("the top of the page", () => {
  it("names the page and says chats aren't saved", () => {
    setUp();

    expect(screen.getByRole("heading", { level: 1, name: "Ask Embr" })).toBeInTheDocument();
    expect(screen.getByText("Chats aren’t saved. Leaving this page clears it.")).toBeInTheDocument();
  });

  it("clears the chat on New chat, back to the greeting and questions to start with", async () => {
    setUp();
    ask("What helps stiff hands?");
    expect(await findShown("From the guides: Warm water helps.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "New chat" }));

    expect(screen.queryByText("What helps stiff hands?")).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Conversation" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "What exercises are good for sore knees?" })).toBeInTheDocument();
  });

  it("stops an answer being written on New chat (Review Focus 2)", async () => {
    const reply = openChatReply();
    server.use(http.post(CHAT, reply.response));
    setUp();
    ask("What helps?");
    act(() => reply.send({ type: "text", text: "Warm" }));
    expect(await screen.findByText("Warm")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "New chat" }));

    expect(screen.queryByText("Warm")).not.toBeInTheDocument();
    expect(screen.queryByText(AI_DOWN)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled(); // empty box, not busy
  });
});

describe("the notice", () => {
  it("is always there, and Learn more says the rest", () => {
    setUp();
    expect(
      screen.getByText(
        "General information, not medical advice. Messages go to our AI providers and aren’t saved by Embr.",
      ),
    ).toBeInTheDocument();
    const more = screen.getByRole("button", { name: "Learn more" });
    expect(more).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(more);

    expect(more).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText(
        "Ask Embr answers from trusted health guides, such as the US National Institutes of Health. It isn’t a doctor and can’t give medical advice. To write answers, your messages and your ‘about you’ answers are sent to our AI providers, Anthropic and Voyage AI, under their privacy policies. Embr doesn’t save your chats; they’re cleared when you leave this page. Your check-ins are never shared with the AI. Voyage AI may use your messages to improve its models.",
      ),
    ).toBeInTheDocument();
  });
});

describe("a new chat", () => {
  it("greets by first name, with three questions to start", () => {
    setUp();

    expect(screen.getByText("Hi Alex. Ask me anything about living with OA.")).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: /\?$/ }).map((button) => button.textContent),
    ).toEqual(["What exercises are good for sore knees?", "How can I sleep better with joint pain?", "What is OA?"]);
  });

  it("says 'there' without a name", () => {
    setUp(oa, null);

    expect(screen.getByText("Hi there. Ask me anything about living with OA.")).toBeInTheDocument();
  });

  it("asks a question to start with when it's tapped, then puts them away", async () => {
    setUp();

    fireEvent.click(screen.getByRole("button", { name: "What is OA?" }));

    expect(within(conversation()).getByText("What is OA?")).toBeInTheDocument();
    expect(await findShown("From the guides: Warm water helps.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "What exercises are good for sore knees?" })).not.toBeInTheDocument();
  });
});

describe("the first visit", () => {
  it("asks the three questions when nothing is saved, then greets", async () => {
    setUp(null);
    expect(screen.getByText("Which kind of arthritis do you have?")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Rheumatoid arthritis (RA)" }));
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText(SAVED_LINE)).toBeInTheDocument();
    expect(screen.getByText(/^Hi Alex\. Ask me anything/)).toBeInTheDocument();
    expect(screen.queryByText("Which kind of arthritis do you have?")).not.toBeInTheDocument();
  });

  it("says no problem on Skip for now, with general questions to start", () => {
    setUp(null);

    fireEvent.click(screen.getByRole("button", { name: "Skip for now" }));

    expect(screen.getByText("No problem. You can ask me anything about living with arthritis.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "What is arthritis?" })).toBeInTheDocument();
  });

  it("puts the questions away when someone asks straight away", async () => {
    setUp(null);

    ask("What helps stiff hands?");

    expect(screen.queryByText("Which kind of arthritis do you have?")).not.toBeInTheDocument();
    expect(screen.queryByText(/^No problem\./)).not.toBeInTheDocument();
    expect(await findShown("From the guides: Warm water helps.")).toBeInTheDocument();
  });
});

describe("New for you", () => {
  /** Answers each load of the picks with `reply()`, and counts the loads */
  function newsReplies(reply: () => Response | Promise<Response>) {
    const loads: string[] = [];
    server.use(
      http.get(NEWS, () => {
        loads.push("load");
        return reply();
      }),
    );
    return loads;
  }

  const cards = () => screen.queryByRole("region", { name: "New for you" });

  it("shows nothing while the picks load", () => {
    newsReplies(() => new Promise<Response>(() => {}));
    setUp();

    expect(cards()).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "What exercises are good for sore knees?" })).toBeInTheDocument();
  });

  it("shows nothing when the picks can't load, and the chat still works", async () => {
    const loads = newsReplies(() => new HttpResponse(null, { status: 500 }));
    setUp();
    await waitFor(() => expect(loads.length).toBeGreaterThan(0));

    ask("What helps stiff hands?");

    expect(await findShown("From the guides: Warm water helps.")).toBeInTheDocument();
    expect(cards()).not.toBeInTheDocument();
  });

  it("shows nothing when nothing matches", async () => {
    const loads = newsReplies(() => HttpResponse.json([]));
    setUp();
    await waitFor(() => expect(loads).toHaveLength(1));

    expect(cards()).not.toBeInTheDocument();
  });

  it("shows the cards between the greeting and the questions to start with", async () => {
    newsReplies(() => HttpResponse.json([apiNewsCard()]));
    setUp();

    const section = await screen.findByRole("region", { name: "New for you" });
    expect(within(section).getByRole("link", { name: "A new jar opener (opens in a new tab)" })).toBeInTheDocument();
    const greetingLine = screen.getByText(/^Hi Alex\. Ask me anything/);
    const questions = screen.getByRole("list", { name: "Questions to start with" });
    expect(greetingLine.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(section.compareDocumentPosition(questions) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("puts the cards away after a question, and brings the same ones back on New chat", async () => {
    const loads = newsReplies(() => HttpResponse.json([apiNewsCard()]));
    setUp();
    await screen.findByRole("region", { name: "New for you" });

    ask("What helps stiff hands?");
    await findShown("From the guides: Warm water helps.");
    expect(cards()).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "New chat" }));

    expect(cards()).toBeInTheDocument();
    expect(loads).toHaveLength(1);
  });

  it("loads the picks again once the first-visit answers are saved", async () => {
    const loads = newsReplies(() => HttpResponse.json(loads.length > 1 ? [apiNewsCard()] : []));
    setUp(null);
    await waitFor(() => expect(loads).toHaveLength(1));

    fireEvent.click(screen.getByRole("button", { name: "Osteoarthritis (OA)" }));
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("region", { name: "New for you" })).toBeInTheDocument();
    expect(loads).toHaveLength(2);
  });
});

describe("asking", () => {
  it("shows the question, the thinking line, then the answer", async () => {
    const reply = openChatReply();
    server.use(http.post(CHAT, reply.response));
    setUp();

    ask("What helps stiff hands?");

    expect(within(conversation()).getByText("What helps stiff hands?")).toBeInTheDocument();
    expect(within(conversation()).getByText("Looking through trusted guides…")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Your question" })).toHaveValue("");

    act(() => {
      reply.send({ type: "remaining", left: 20 });
      reply.send({ type: "text", text: "Warm water helps." });
    });
    expect(await within(conversation()).findByText("Warm water helps.")).toBeInTheDocument();
    expect(within(conversation()).queryByText("Looking through trusted guides…")).not.toBeInTheDocument();
    act(() => {
      reply.send({ type: "done" });
      reply.end();
    });
  });

  it("tells screen reader users who said what", async () => {
    setUp();

    ask("What helps stiff hands?");

    await findShown("From the guides: Warm water helps.");
    const [question, answer] = within(conversation()).getAllByRole("listitem");
    expect(question).toHaveTextContent(/^You: What helps stiff hands\?$/);
    expect(answer).toHaveTextContent(/Ask Embr: From the guides: Warm water helps\./);
  });

  it("lists the sources, each opening in a new tab", async () => {
    setUp();

    ask("What helps stiff hands?");

    const link = await screen.findByRole("link", { name: "Living with arthritis · NIAMS (opens in a new tab)" });
    expect(link).toHaveAttribute("href", "https://example.org/guide");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("Sources")).toBeInTheDocument();
  });

  it.each([
    ["not_in_guides", /^I couldn’t find that in my trusted guides/],
    ["medical", /^I can’t help with medication, diagnosis or treatment decisions\./],
    ["emergency", /^This could be urgent\./],
    ["crisis", /call or text 9-8-8 any time/],
    ["off_topic", /^I can only help with questions about living with arthritis\./],
  ] as const)("shows the fixed reply for %s", async (reason, words) => {
    replyWith([{ type: "remaining", left: 20 }, { type: "fixed", reason }, { type: "done" }]);
    setUp();

    ask("Something");

    expect(await within(conversation()).findByText(words)).toBeInTheDocument();
  });

  it("reads the whole reply to screen readers once it's finished", async () => {
    setUp();

    ask("What helps stiff hands?");

    await waitFor(() =>
      expect(screen.getByTestId("chat-status")).toHaveTextContent("From the guides: Warm water helps."),
    );
  });
});

describe("remembering something new", () => {
  const withSuggestion: ApiChatEvent[] = [
    ...ANSWER_EVENTS.slice(0, -1),
    { type: "suggestion", condition: null, joints: ["hips"], topics: [] },
    { type: "done" },
  ];

  it("saves it on Update, added to what's saved", async () => {
    replyWith(withSuggestion);
    const saves: unknown[] = [];
    server.use(
      http.put(ABOUT_YOU, async ({ request }) => {
        const body = (await request.json()) as AboutYou;
        saves.push(body);
        return HttpResponse.json(apiAboutYou(body));
      }),
    );
    setUp();
    ask("My hips hurt");

    expect(await screen.findByText("Want me to remember this? Add: Hips.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Update" }));

    expect(await findShown(SAVED_LINE)).toBeInTheDocument();
    expect(saves).toEqual([{ condition: "oa", joints: ["knees", "hips"], topics: ["sleep_energy"] }]);
    expect(screen.queryByRole("button", { name: "Update" })).not.toBeInTheDocument();
  });

  it("forgets the offer on No thanks", async () => {
    replyWith(withSuggestion);
    setUp();
    ask("My hips hurt");

    fireEvent.click(await screen.findByRole("button", { name: "No thanks" }));

    expect(screen.queryByText("Want me to remember this? Add: Hips.")).not.toBeInTheDocument();
  });

  it("keeps the buttons when saving fails", async () => {
    replyWith(withSuggestion);
    server.use(http.put(ABOUT_YOU, () => HttpResponse.json({}, { status: 500 })));
    setUp();
    ask("My hips hurt");

    fireEvent.click(await screen.findByRole("button", { name: "Update" }));

    expect(await screen.findByText("Couldn’t save that. Please try again.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Update" })).toBeEnabled();
  });
});

describe("the day's limit", () => {
  it("says how many questions are left once it's 5 or fewer", async () => {
    replyWith([{ type: "remaining", left: 3 }, ...ANSWER_EVENTS.slice(1)]);
    setUp();

    ask("What helps?");

    expect(await screen.findByText("3 questions left today")).toBeInTheDocument();
  });

  it("turns the box off once the limit is reached", async () => {
    replyWith([{ type: "remaining", left: 0 }, { type: "fixed", reason: "limit", retry_in_hours: 4 }, { type: "done" }]);
    setUp();

    ask("One more?");

    expect(
      await findShown("You’ve reached today’s limit of 30 questions. You can ask again in about 4 hours."),
    ).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Your question" })).toBeDisabled();
  });
});

describe("when it goes wrong", () => {
  it("says the AI isn't answering, and Try again asks again", async () => {
    let first = true;
    server.use(
      http.post(CHAT, () => {
        const reply = first
          ? chatReply([{ type: "remaining", left: 9 }, { type: "error", code: "ai_unavailable" }, { type: "done" }])
          : chatReply(ANSWER_EVENTS);
        first = false;
        return reply;
      }),
    );
    setUp();
    ask("What helps?");

    expect(await findShown(AI_DOWN)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await findShown("From the guides: Warm water helps.")).toBeInTheDocument();
    expect(within(conversation()).queryByText(AI_DOWN)).not.toBeInTheDocument();
    expect(within(conversation()).getAllByText("What helps?")).toHaveLength(1);
  });

  it("asks an expired sign-in to sign in again, with no Try again", async () => {
    server.use(http.post(CHAT, () => HttpResponse.json({}, { status: 401 })));
    setUp();
    ask("What helps?");

    expect(await findShown("Your sign-in has expired. Sign in again to use Ask Embr.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it.each([
    ["our side", () => HttpResponse.json({}, { status: 500 }), "Something went wrong on our side. Try again in a moment."],
    ["no answer", () => HttpResponse.error(), "Couldn’t reach Embr. Check your internet connection, then try again."],
  ])("says what went wrong: %s", async (_, reply, words) => {
    server.use(http.post(CHAT, reply));
    setUp();
    ask("What helps?");

    expect(await findShown(words)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("says the browser is offline", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    server.use(http.post(CHAT, () => HttpResponse.error()));
    setUp();
    ask("What helps?");

    expect(await findShown("You seem to be offline. Check your connection and try again.")).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("offers Try again only on the newest problem", async () => {
    server.use(http.post(CHAT, () => HttpResponse.json({}, { status: 500 })));
    setUp();
    ask("First?");
    await screen.findByRole("button", { name: "Try again" });
    ask("Second?");

    await waitFor(() => expect(within(conversation()).getAllByText(/^Something went wrong on our side/)).toHaveLength(2));
    expect(screen.getAllByRole("button", { name: "Try again" })).toHaveLength(1);
  });
});
