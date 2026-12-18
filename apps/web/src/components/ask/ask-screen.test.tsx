import { fireEvent, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { clerkStillLoading, signInAs } from "@/test/clerk";
import { renderInApp } from "@/test/render";
import { API_URL, apiAboutYou, server } from "@/test/server";

import { AskScreen } from "./ask-screen";

const ABOUT_YOU = `${API_URL}/v1/me/about-you`;

describe("AskScreen", () => {
  it("waits for Clerk instead of flashing the wrong page", () => {
    clerkStillLoading();
    renderInApp(<AskScreen />);

    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    expect(screen.getByText("Loading")).toBeInTheDocument();
  });

  it("is locked for guests, with the spec's words", () => {
    renderInApp(<AskScreen />);

    expect(screen.getByTestId("lock")).toBeInTheDocument();
    expect(screen.getByText("Ask Embr, for members")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Questions about living with arthritis?");
    expect(
      screen.getByText("Ask Embr answers from trusted health guides and brings you what’s new for you. Sign in to start."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sign in to unlock/ })).toHaveAttribute("href", "/sign-in");
    expect(screen.getByText("Free to join.")).toBeInTheDocument();
  });

  it("shows grey shapes while it loads what Ask Embr knows", () => {
    signInAs();
    server.use(http.get(ABOUT_YOU, () => new Promise<Response>(() => {})));
    renderInApp(<AskScreen />);

    expect(screen.getByText("Loading Ask Embr")).toBeInTheDocument();
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
  });

  it("says so when that fails, and Try again loads it again", async () => {
    signInAs();
    let fail = true;
    server.use(
      http.get(ABOUT_YOU, () =>
        fail ? HttpResponse.json({}, { status: 500 }) : HttpResponse.json(apiAboutYou({ condition: "oa", joints: [], topics: [] })),
      ),
    );
    renderInApp(<AskScreen />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t load Ask Embr. Please try again.");
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));

    expect(await screen.findByRole("heading", { level: 1, name: "Ask Embr" })).toBeInTheDocument();
  });

  it("asks an expired sign-in to sign in again, without Try again", async () => {
    signInAs();
    server.use(http.get(ABOUT_YOU, () => HttpResponse.json({}, { status: 401 })));
    renderInApp(<AskScreen />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your sign-in has expired. Sign in again to use Ask Embr.",
    );
    expect(screen.queryByRole("button", { name: /Try again/ })).not.toBeInTheDocument();
  });

  it("opens the chat once it knows", async () => {
    signInAs();
    renderInApp(<AskScreen />);

    expect(await screen.findByRole("heading", { level: 1, name: "Ask Embr" })).toBeInTheDocument();
  });
});
