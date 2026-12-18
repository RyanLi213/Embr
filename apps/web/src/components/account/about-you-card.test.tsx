import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import type { AboutYou } from "@/lib/about-you";
import { signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import { API_URL, apiAboutYou, server } from "@/test/server";

import { AboutYouCard } from "./about-you-card";

const URL_PATH = `${API_URL}/v1/me/about-you`;
const TITLE = "What Ask Embr knows about you";
const EMPTY =
  "Nothing saved yet. Tell Ask Embr a little about your arthritis, so it can point you to what fits you.";

const saved: AboutYou = { condition: "both", joints: ["hands_wrists", "knees"], topics: ["research_news"] };

/** The fake API's saved answers (null for none) */
function answersWith(aboutYou: AboutYou | null) {
  server.use(http.get(URL_PATH, () => HttpResponse.json(aboutYou ? apiAboutYou(aboutYou) : null)));
}

/** Everything the fake API was asked to save */
function listenForSaves(reply?: () => Response | Promise<Response>) {
  const sent: unknown[] = [];
  server.use(
    http.put(URL_PATH, async ({ request }) => {
      const body = (await request.json()) as AboutYou;
      sent.push(body);
      return reply ? reply() : HttpResponse.json(apiAboutYou(body));
    }),
  );
  return sent;
}

/** How many times the fake API was asked to delete */
function listenForDeletes(reply: () => Response | Promise<Response> = () => new HttpResponse(null, { status: 204 })) {
  const asked: string[] = [];
  server.use(
    http.delete(URL_PATH, () => {
      asked.push("delete");
      return reply();
    }),
  );
  return asked;
}

/** A request that waits until `release()` is called, to see what shows meanwhile */
function held(reply: () => Response) {
  let release = () => {};
  const waiting = new Promise<void>((resolve) => (release = resolve));
  return { reply: async () => (await waiting, reply()), release: () => release() };
}

const button = (name: string) => screen.getByRole("button", { name });
const row = (label: string) => screen.getByText(label, { selector: "dt" }).nextElementSibling;

async function openQuestions() {
  fireEvent.click(await screen.findByRole("button", { name: "Add" }));
}

function pick(...labels: string[]) {
  for (const label of labels) fireEvent.click(screen.getByLabelText(label));
}

beforeEach(() => {
  signInAs();
});

describe("AboutYouCard", () => {
  it("shows its title and a loading shape while the answers load", async () => {
    renderInApp(<AboutYouCard />);

    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
    expect(screen.getByText("Loading what Ask Embr knows about you").closest("[role=status]")).not.toBeNull();
    await screen.findByText(EMPTY);
  });

  it("says when the answers couldn't load, and loads again on Try again", async () => {
    let failing = true;
    server.use(
      http.get(URL_PATH, () => (failing ? HttpResponse.json({}, { status: 500 }) : HttpResponse.json(null))),
    );
    renderInApp(<AboutYouCard />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t load this. Please try again.");
    failing = false;
    fireEvent.click(button("Try again"));

    expect(await screen.findByText(EMPTY)).toBeInTheDocument();
  });

  it("says to sign in again when the sign-in expired while loading, with nothing to try again", async () => {
    server.use(http.get(URL_PATH, () => HttpResponse.json({}, { status: 401 })));
    renderInApp(<AboutYouCard />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your sign-in has expired. Sign in again to see this.",
    );
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("invites the person to add answers when nothing is saved", async () => {
    renderInApp(<AboutYouCard />);

    expect(await screen.findByText(EMPTY)).toBeInTheDocument();
    expect(button("Add")).toBeInTheDocument();
  });

  it("asks the three questions when Add is tapped", async () => {
    renderInApp(<AboutYouCard />);
    await openQuestions();

    const kind = screen.getByRole("radiogroup", { name: "Which kind of arthritis do you have?" });
    expect(within(kind).getAllByRole("radio").map((radio) => radio.closest("label")?.textContent)).toEqual([
      "Rheumatoid arthritis (RA)",
      "Osteoarthritis (OA)",
      "Both",
      "Another kind",
      "Not sure",
    ]);
    const joints = screen.getByRole("group", { name: "Which joints bother you most? Pick any." });
    expect(within(joints).getAllByRole("checkbox")).toHaveLength(7);
    const topics = screen.getByRole("group", { name: "What would you like to hear about? Pick any." });
    expect(within(topics).getAllByRole("checkbox")).toHaveLength(6);
    expect(button("Save")).toBeInTheDocument();
    expect(button("Cancel")).toBeInTheDocument();
  });

  it("sends nothing until a kind of arthritis is picked", async () => {
    const sent = listenForSaves();
    renderInApp(<AboutYouCard />);
    await openQuestions();

    pick("Knees");
    fireEvent.click(button("Save"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Pick which kind of arthritis you have first.");
    expect(sent).toEqual([]);
  });

  it("saves the picks, then shows them with Saved.", async () => {
    const sent = listenForSaves();
    renderInApp(<AboutYouCard />);
    await openQuestions();

    pick("Both", "Knees", "Hands and wrists", "Research news");
    fireEvent.click(button("Save"));

    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(sent).toEqual([{ condition: "both", joints: ["knees", "hands_wrists"], topics: ["research_news"] }]);
    expect(row("Arthritis")).toHaveTextContent("Both RA and OA");
    expect(row("Joints")).toHaveTextContent("Hands and wrists, Knees");
    expect(row("Topics")).toHaveTextContent("Research news");
  });

  it("stops saying Saved. once the person moves on to deleting", async () => {
    listenForSaves();
    renderInApp(<AboutYouCard />);
    await openQuestions();
    pick("Both");
    fireEvent.click(button("Save"));
    await screen.findByText("Saved.");

    fireEvent.click(button("Delete"));

    expect(screen.queryByText("Saved.")).not.toBeInTheDocument();
  });

  it("shows Saving… while saving, and can't be pressed again", async () => {
    const save = held(() => HttpResponse.json(apiAboutYou(saved)));
    const sent = listenForSaves(save.reply);
    renderInApp(<AboutYouCard />);
    await openQuestions();

    pick("Both");
    fireEvent.click(button("Save"));

    expect(await screen.findByRole("button", { name: "Saving…" })).toBeDisabled();
    fireEvent.click(button("Saving…"));
    save.release();
    await screen.findByText("Saved.");
    expect(sent).toHaveLength(1);
  });

  it("shows the saved answers, with None picked for an empty list", async () => {
    answersWith({ condition: "ra", joints: [], topics: ["sleep_energy", "gadgets_tools"] });
    renderInApp(<AboutYouCard />);

    expect(await screen.findByRole("heading", { name: TITLE })).toBeInTheDocument();
    await waitFor(() => expect(row("Arthritis")).toHaveTextContent("Rheumatoid arthritis (RA)"));
    expect(row("Joints")).toHaveTextContent("None picked");
    expect(row("Topics")).toHaveTextContent("Gadgets and tools, Sleep and energy");
    expect(button("Change")).toBeInTheDocument();
    expect(button("Delete")).toBeInTheDocument();
  });

  it("starts Change with the saved answers picked, and Cancel changes nothing", async () => {
    answersWith(saved);
    const sent = listenForSaves();
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Change" }));

    expect(screen.getByLabelText("Both")).toBeChecked();
    expect(screen.getByLabelText("Hands and wrists")).toBeChecked();
    expect(screen.getByLabelText("Knees")).toBeChecked();
    expect(screen.getByLabelText("Hips")).not.toBeChecked();
    expect(screen.getByLabelText("Research news")).toBeChecked();

    pick("Hips");
    fireEvent.click(button("Cancel"));

    expect(row("Joints")).toHaveTextContent("Hands and wrists, Knees");
    expect(sent).toEqual([]);
  });

  it("saves a change, including a pick taken away", async () => {
    answersWith(saved);
    const sent = listenForSaves();
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Change" }));
    pick("Knees", "Osteoarthritis (OA)");
    fireEvent.click(button("Save"));

    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(sent).toEqual([{ condition: "oa", joints: ["hands_wrists"], topics: ["research_news"] }]);
    expect(row("Joints")).toHaveTextContent("Hands and wrists");
  });

  it("keeps the picks when saving fails", async () => {
    listenForSaves(() => HttpResponse.json({}, { status: 500 }));
    renderInApp(<AboutYouCard />);
    await openQuestions();

    pick("Osteoarthritis (OA)", "Hips");
    fireEvent.click(button("Save"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t save that. Please try again.");
    expect(screen.getByLabelText("Osteoarthritis (OA)")).toBeChecked();
    expect(screen.getByLabelText("Hips")).toBeChecked();
    expect(button("Save")).toBeEnabled();
  });

  it("says to sign in again when the sign-in expired while saving", async () => {
    listenForSaves(() => HttpResponse.json({}, { status: 401 }));
    renderInApp(<AboutYouCard />);
    await openQuestions();

    pick("Not sure");
    fireEvent.click(button("Save"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your sign-in has expired. Sign in again to save this.",
    );
  });

  it("asks before deleting, and Cancel keeps the answers", async () => {
    answersWith(saved);
    const asked = listenForDeletes();
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    expect(screen.getByText("Delete what Ask Embr knows about you?")).toBeInTheDocument();
    expect(screen.getByText("It will ask again next time.")).toBeInTheDocument();
    fireEvent.click(button("Cancel"));

    expect(row("Arthritis")).toHaveTextContent("Both RA and OA");
    expect(button("Change")).toBeInTheDocument();
    expect(asked).toEqual([]);
  });

  it("puts focus on Cancel when asking to delete", async () => {
    answersWith(saved);
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    expect(button("Cancel")).toHaveFocus();
  });

  it("deletes once confirmed, says Deleted., then invites adding again", async () => {
    answersWith(saved);
    const asked = listenForDeletes();
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    fireEvent.click(button("Delete"));

    expect(await screen.findByText("Deleted.")).toBeInTheDocument();
    expect(screen.getByText(EMPTY)).toBeInTheDocument();
    expect(button("Add")).toBeInTheDocument();
    expect(asked).toEqual(["delete"]);
  });

  it("shows Deleting… while deleting, and can't be pressed again", async () => {
    answersWith(saved);
    const removal = held(() => new HttpResponse(null, { status: 204 }));
    const asked = listenForDeletes(removal.reply);
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    fireEvent.click(button("Delete"));

    expect(await screen.findByRole("button", { name: "Deleting…" })).toBeDisabled();
    fireEvent.click(button("Deleting…"));
    removal.release();
    await screen.findByText("Deleted.");
    expect(asked).toHaveLength(1);
  });

  it("keeps the answers when deleting fails, saying so", async () => {
    answersWith(saved);
    listenForDeletes(() => HttpResponse.error());
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    fireEvent.click(button("Delete"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t delete that. Please try again.");
    expect(row("Arthritis")).toHaveTextContent("Both RA and OA");
  });

  it("says to sign in again when the sign-in expired while deleting", async () => {
    answersWith(saved);
    listenForDeletes(() => HttpResponse.json({}, { status: 401 }));
    renderInApp(<AboutYouCard />);

    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    fireEvent.click(button("Delete"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your sign-in has expired. Sign in again to delete this.",
    );
  });
});
