import { describe, expect, it } from "vitest";

import { aboutYouSchema, CONDITIONS, conditionLabel, JOINTS, labelsOf, TOPICS } from "./about-you";

describe("the lists", () => {
  it("name every kind of arthritis the way the screens show them", () => {
    expect(CONDITIONS).toEqual([
      { value: "ra", label: "Rheumatoid arthritis (RA)" },
      { value: "oa", label: "Osteoarthritis (OA)" },
      { value: "both", label: "Both" },
      { value: "other", label: "Another kind" },
      { value: "not_sure", label: "Not sure" },
    ]);
  });

  it("name every joint the way the screens show them", () => {
    expect(JOINTS.map((joint) => joint.label)).toEqual([
      "Hands and wrists",
      "Knees",
      "Hips",
      "Back and neck",
      "Feet and ankles",
      "Shoulders",
      "Elbows",
    ]);
  });

  it("name every topic the way the screens show them", () => {
    expect(TOPICS.map((topic) => topic.label)).toEqual([
      "Gadgets and tools",
      "Exercise and movement",
      "Research news",
      "Sleep and energy",
      "Work and travel",
      "Mood and coping",
    ]);
  });
});

describe("conditionLabel", () => {
  it("spells out Both on the card, where there's no question above it", () => {
    expect(conditionLabel("both", { onCard: true })).toBe("Both RA and OA");
    expect(conditionLabel("both", { onCard: false })).toBe("Both");
  });

  it("uses the list's label for everything else", () => {
    expect(conditionLabel("ra", { onCard: true })).toBe("Rheumatoid arthritis (RA)");
    expect(conditionLabel("not_sure", { onCard: false })).toBe("Not sure");
  });
});

describe("labelsOf", () => {
  it("gives the labels in the list's order, whatever order they were picked in", () => {
    expect(labelsOf(["knees", "hands_wrists"], JOINTS)).toEqual(["Hands and wrists", "Knees"]);
  });

  it("gives nothing for nothing picked", () => {
    expect(labelsOf([], TOPICS)).toEqual([]);
  });
});

describe("aboutYouSchema", () => {
  const good = { condition: "ra", joints: ["hands_wrists"], topics: [] };

  it("accepts answers picked from the lists, with joints and topics allowed to be empty", () => {
    expect(aboutYouSchema.parse(good)).toEqual(good);
    expect(aboutYouSchema.parse({ ...good, joints: [] })).toEqual({ ...good, joints: [] });
  });

  it.each([{ condition: "lupus" }, { joints: ["toes"] }, { topics: ["diet"] }, { condition: undefined }])(
    "refuses %o",
    (change) => {
      expect(aboutYouSchema.safeParse({ ...good, ...change }).success).toBe(false);
    },
  );

  it("refuses the same pick twice", () => {
    expect(aboutYouSchema.safeParse({ ...good, joints: ["knees", "knees"] }).success).toBe(false);
  });

  it("puts picks into the lists' order, as the API does", () => {
    const parsed = aboutYouSchema.parse({ ...good, topics: ["mood_coping", "gadgets_tools"] });

    expect(parsed.topics).toEqual(["gadgets_tools", "mood_coping"]);
  });
});
