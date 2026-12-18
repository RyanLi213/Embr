import { fireEvent, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import { API_URL, server } from "@/test/server";

import { FirstVisit } from "./first-visit";

const ABOUT_YOU = `${API_URL}/v1/me/about-you`;
const QUESTION_1 = "Which kind of arthritis do you have?";
const QUESTION_2 = "Which joints bother you most? Pick any.";
const QUESTION_3 = "What would you like to hear about? Pick any.";

function setUp() {
  signInAs();
  const onDone = vi.fn();
  renderInApp(<FirstVisit onDone={onDone} />);
  return onDone;
}

const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const tick = (name: string) => fireEvent.click(screen.getByRole("checkbox", { name }));

/** Listens for saves, answering with `reply` */
function listenForSaves(reply = () => new Response(null, { status: 500 }) as Response) {
  const saves: unknown[] = [];
  server.use(
    http.put(ABOUT_YOU, async ({ request }) => {
      saves.push(await request.json());
      return reply();
    }),
  );
  return saves;
}

describe("FirstVisit", () => {
  it("says hello and asks which kind of arthritis, with five answers", () => {
    setUp();

    expect(
      screen.getByText(
        "Hi! I’m Embr’s assistant. I answer questions about living with arthritis, using trusted health guides. Three quick questions first, so I can point you to what fits you.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(QUESTION_1)).toBeInTheDocument();
    const answers = screen.getAllByRole("button").map((button) => button.textContent);
    expect(answers).toEqual([
      "Rheumatoid arthritis (RA)",
      "Osteoarthritis (OA)",
      "Both",
      "Another kind",
      "Not sure",
      "Skip for now",
    ]);
  });

  it("goes through the three questions, then saves what was picked", async () => {
    const saves = listenForSaves(() => HttpResponse.json({ condition: "both", joints: ["knees"], topics: [], updated_at: "2026-12-18T00:00:00Z" }));
    const onDone = setUp();

    click("Both");
    expect(screen.getByText(QUESTION_2)).toHaveFocus();
    tick("Knees");
    click("Done");
    expect(screen.getByText(QUESTION_3)).toHaveFocus();
    click("Done");

    expect(screen.getByText("Here’s what I’ll remember: Both RA and OA · Knees.")).toHaveFocus();
    click("Save");

    await waitFor(() => expect(onDone).toHaveBeenCalledWith("saved"));
    expect(saves).toEqual([{ condition: "both", joints: ["knees"], topics: [] }]);
  });

  it("goes back to the first question with the picks kept on Change", () => {
    setUp();
    click("Osteoarthritis (OA)");
    tick("Hips");
    click("Done");
    tick("Sleep and energy");
    click("Done");

    click("Change");

    expect(screen.getByText(QUESTION_1)).toHaveFocus();
    expect(screen.getByRole("button", { name: "Osteoarthritis (OA)" })).toHaveAttribute("aria-pressed", "true");
    click("Osteoarthritis (OA)");
    expect(screen.getByRole("checkbox", { name: "Hips" })).toBeChecked();
    click("Done");
    expect(screen.getByRole("checkbox", { name: "Sleep and energy" })).toBeChecked();
  });

  it("keeps Save when saving fails, and says so", async () => {
    listenForSaves(() => HttpResponse.json({}, { status: 500 }));
    const onDone = setUp();
    click("Not sure");
    click("Done");
    click("Done");

    click("Save");

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t save that. Please try again.");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    expect(onDone).not.toHaveBeenCalled();
  });

  it("asks an expired sign-in to sign in again", async () => {
    listenForSaves(() => HttpResponse.json({}, { status: 401 }));
    setUp();
    click("Another kind");
    click("Done");
    click("Done");

    click("Save");

    expect(await screen.findByRole("alert")).toHaveTextContent("Your sign-in has expired. Sign in again to save this.");
  });

  it("can be skipped without saving anything", () => {
    const saves = listenForSaves();
    const onDone = setUp();

    click("Skip for now");

    expect(onDone).toHaveBeenCalledWith("skipped");
    expect(saves).toEqual([]);
  });
});
