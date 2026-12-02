import { describe, expect, it } from "vitest";

import { buttonVariants } from "./button";

// Links styled as buttons use these classes directly. When two classes clash,
// the browser doesn't pick the one written last, so only one may be left.
describe("buttonVariants", () => {
  it("gives a large button only its own text size and weight", () => {
    const classes = buttonVariants({ size: "xl" }).split(" ");

    expect(classes).toContain("text-base");
    expect(classes).not.toContain("text-sm");
    expect(classes).toContain("font-extrabold");
    expect(classes).not.toContain("font-medium");
  });

  it("lets a link's own classes win over the button's", () => {
    const classes = buttonVariants({ size: "xl", className: "h-auto whitespace-normal" }).split(" ");

    expect(classes).toContain("whitespace-normal");
    expect(classes).not.toContain("whitespace-nowrap");
    expect(classes).toContain("h-auto");
    expect(classes).not.toContain("h-14");
  });
});
