import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { apiNewsCard } from "@/test/server";

import { NewForYou } from "./new-for-you";

describe("NewForYou", () => {
  it("shows nothing when there are no picks", () => {
    const { container } = render(<NewForYou picks={[]} />);

    expect(container).toBeEmptyDOMElement();
  });

  it("shows each pick under the heading, with the note about AI under the cards", () => {
    render(<NewForYou picks={[apiNewsCard(), apiNewsCard({ title: "Sleep and pain", summary: "How pain and sleep affect each other.", url: "https://nih.gov/sleep" })]} />);

    const section = screen.getByRole("region", { name: "New for you" });
    expect(within(section).getByRole("heading", { level: 2, name: "New for you" })).toBeInTheDocument();
    expect(within(section).getAllByRole("listitem")).toHaveLength(2);
    expect(
      within(section).getByText("A jar opener that grips the lid for you, so it takes less hand strength."),
    ).toBeInTheDocument();
    expect(within(section).getByText("Summaries written by AI from outside articles.")).toBeInTheDocument();
  });

  it("links the title to the article, opening in a new tab", () => {
    render(<NewForYou picks={[apiNewsCard()]} />);

    const link = screen.getByRole("link", { name: "A new jar opener (opens in a new tab)" });
    expect(link).toHaveAttribute("href", "https://www.arthritis.org/news/jar-opener");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("says where it's from and when, like Dec 17, 2026", () => {
    render(<NewForYou picks={[apiNewsCard()]} />);

    expect(screen.getByText("From Arthritis Foundation · Dec 17, 2026")).toBeInTheDocument();
  });

  it("says only where it's from when the day isn't known", () => {
    render(<NewForYou picks={[apiNewsCard({ published_on: null })]} />);

    expect(screen.getByText("From Arthritis Foundation")).toBeInTheDocument();
  });

  it("shows a title whose address isn't a web page as plain text, not a link", () => {
    render(<NewForYou picks={[apiNewsCard({ url: "javascript:alert(1)" })]} />);

    expect(screen.getByText("A new jar opener")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
