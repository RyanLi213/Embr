import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CheckInsError } from "@/lib/problems";

import { UNDO_SECONDS, type UndoOffer, UndoProvider, useOfferUndo } from "./undo-provider";

/** A button that offers this Undo when tapped */
function Offer({ offer }: { offer: UndoOffer }) {
  const offerUndo = useOfferUndo();
  return <button onClick={() => offerUndo(offer)}>Change something</button>;
}

function renderOffering(offer: UndoOffer) {
  render(
    <UndoProvider>
      <Offer offer={offer} />
    </UndoProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Change something" }));
}

describe("UndoProvider", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("offers Undo, and says when things are back", async () => {
    const undo = vi.fn(async () => {});
    renderOffering({ message: "Check-in for Friday, November 20 deleted.", undo });

    expect(screen.getByRole("status")).toHaveTextContent("Check-in for Friday, November 20 deleted.");
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Undo" })));

    expect(undo).toHaveBeenCalledOnce();
    expect(screen.getByRole("status")).toHaveTextContent("Done, it’s back the way it was.");
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
  });

  it("says so if undoing failed, and lets it be tried again", async () => {
    const undo = vi.fn(async () => {
      throw new CheckInsError("unreachable", "no answer");
    });
    renderOffering({ message: "Check-in deleted.", undo });

    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Undo" })));

    expect(screen.getByRole("status")).toHaveTextContent(
      "Couldn’t undo. Couldn’t reach Embr. Check your internet connection, then try again.",
    );
    expect(screen.getByRole("button", { name: "Undo" })).toBeEnabled();
  });

  it("can't be tapped twice while undoing", async () => {
    let finish = () => {};
    const undo = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)));
    renderOffering({ message: "Check-in deleted.", undo });

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(screen.getByRole("button", { name: "Undoing…" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Undoing…" }));

    await act(async () => finish());
    expect(undo).toHaveBeenCalledOnce();
  });

  it(`goes away by itself after ${UNDO_SECONDS} seconds, or when closed`, () => {
    vi.useFakeTimers();
    renderOffering({ message: "Check-in deleted.", undo: vi.fn(async () => {}) });

    act(() => vi.advanceTimersByTime((UNDO_SECONDS - 1) * 1000));
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Change something" }));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });
});
