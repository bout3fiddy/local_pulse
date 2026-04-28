import { describe, expect, test } from "bun:test";

import { annotateFinding, annotateFindings } from "./schema-finding-actions";

describe("annotateFinding", () => {
  test("adds a charter section pointer for description_paragraphs fields", () => {
    const f = annotateFinding({
      field: "description_paragraphs[2]",
      message: "Paragraph has 5 sentences (max 3).",
    });
    expect(f.action).toBe(
      "See the `paragraphs` section of the editorial charter on the `/dev` devdocs page.",
    );
    expect(f.next_action.charter_section).toBe("paragraphs");
  });

  test("maps description → description section (not paragraphs)", () => {
    const f = annotateFinding({ field: "description", message: "x" });
    expect(f.next_action.charter_section).toBe("description");
  });

  test("maps entities[0].links paths → entities section", () => {
    const f = annotateFinding({
      field: "entities[0].links",
      message: "x",
    });
    expect(f.next_action.charter_section).toBe("entities");
  });

  test("maps performers → performers section", () => {
    const f = annotateFinding({ field: "performers", message: "x" });
    expect(f.next_action.charter_section).toBe("performers");
  });

  test("maps embed_urls → embeds section", () => {
    const f = annotateFinding({ field: "embed_urls[0].url", message: "x" });
    expect(f.next_action.charter_section).toBe("embeds");
  });

  test("maps pricing.amount → pricing section", () => {
    const f = annotateFinding({ field: "pricing.amount", message: "x" });
    expect(f.next_action.charter_section).toBe("pricing");
  });

  test("maps lineup_text → lineup section", () => {
    const f = annotateFinding({ field: "lineup_text", message: "x" });
    expect(f.next_action.charter_section).toBe("lineup");
  });

  test("maps tags[0] → tags section", () => {
    const f = annotateFinding({ field: "tags[0]", message: "x" });
    expect(f.next_action.charter_section).toBe("tags");
  });

  test("maps venue_name → venue section", () => {
    const f = annotateFinding({ field: "venue_name", message: "x" });
    expect(f.next_action.charter_section).toBe("venue");
  });

  test("leaves unmapped fields (title, event_datetime_ranges) without action", () => {
    expect(annotateFinding({ field: "title", message: "x" }).action).toBeUndefined();
    expect(
      annotateFinding({ field: "event_datetime_ranges[0]", message: "x" }).action,
    ).toBeUndefined();
  });
});

describe("annotateFindings", () => {
  test("returns a new array without mutating the input", () => {
    const input = [{ field: "description_paragraphs[0]", message: "too long" }];
    const out = annotateFindings(input);
    expect(out).not.toBe(input);
    expect(input[0]).not.toHaveProperty("action");
    expect(out[0]!.action).toBeDefined();
  });
});
