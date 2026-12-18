import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { MessageBox } from "./message-box";

const TOO_LONG = "Please keep it under 1,000 characters.";

function setUp(props: Partial<React.ComponentProps<typeof MessageBox>> = {}) {
  const onSend = vi.fn();
  render(<MessageBox onSend={onSend} busy={false} disabled={false} left={null} {...props} />);
  const box = screen.getByRole("textbox", { name: "Your question" });
  const send = screen.getByRole("button", { name: "Send" });
  return { onSend, box, send };
}

describe("MessageBox", () => {
  it("shows the placeholder, and Send asks and empties the box", () => {
    const { onSend, box, send } = setUp();
    expect(box).toHaveAttribute("placeholder", "Ask about living with arthritis");

    fireEvent.change(box, { target: { value: "What helps stiff hands?" } });
    fireEvent.click(send);

    expect(onSend).toHaveBeenCalledWith("What helps stiff hands?");
    expect(box).toHaveValue("");
  });

  it("sends on Enter, and makes a new line on Shift+Enter", () => {
    const { onSend, box } = setUp();
    fireEvent.change(box, { target: { value: "Line one" } });

    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();

    fireEvent.keyDown(box, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("Line one");
  });

  it("won't send while a word is still being typed with an input method", () => {
    const { onSend, box } = setUp();
    fireEvent.change(box, { target: { value: "関節" } });

    fireEvent.keyDown(box, { key: "Enter", isComposing: true });

    expect(onSend).not.toHaveBeenCalled();
  });

  it("can't send nothing, or only spaces", () => {
    const { onSend, box, send } = setUp();
    expect(send).toBeDisabled();

    fireEvent.change(box, { target: { value: "   " } });
    fireEvent.keyDown(box, { key: "Enter" });

    expect(send).toBeDisabled();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("allows 1,000 characters but not 1,001", () => {
    const { box, send } = setUp();

    fireEvent.change(box, { target: { value: "a".repeat(1000) } });
    expect(send).toBeEnabled();
    expect(screen.queryByText(TOO_LONG)).not.toBeInTheDocument();

    fireEvent.change(box, { target: { value: "a".repeat(1001) } });
    expect(send).toBeDisabled();
    expect(screen.getByText(TOO_LONG)).toBeInTheDocument();
    expect(box).toHaveAccessibleDescription(TOO_LONG);
  });

  it("won't send pasted text far over the limit, even with Enter (Review Focus 5)", () => {
    const { onSend, box } = setUp();

    fireEvent.change(box, { target: { value: "word ".repeat(1000) } });
    fireEvent.keyDown(box, { key: "Enter" });

    expect(screen.getByText(TOO_LONG)).toBeInTheDocument();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("keeps what's typed but won't send while a reply is coming", () => {
    const { onSend, box, send } = setUp({ busy: true });
    fireEvent.change(box, { target: { value: "Next question" } });

    fireEvent.keyDown(box, { key: "Enter" });

    expect(send).toBeDisabled();
    expect(onSend).not.toHaveBeenCalled();
    expect(box).toHaveValue("Next question");
  });

  it("turns off completely once the day's limit is reached", () => {
    const { box, send } = setUp({ disabled: true });

    expect(box).toBeDisabled();
    expect(send).toBeDisabled();
  });

  it("says how many questions are left once 5 or fewer are", () => {
    setUp({ left: 2 });

    expect(screen.getByText("2 questions left today")).toBeInTheDocument();
  });

  it("says nothing about the count above 5", () => {
    setUp({ left: 6 });

    expect(screen.queryByText(/left today/)).not.toBeInTheDocument();
  });
});
