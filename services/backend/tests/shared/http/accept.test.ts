/**
 * Accept-header content negotiation — RFC 9110 §12.5.1 rules.
 */

import { describe, expect, test } from "bun:test";

import {
  parseAcceptHeader,
  pickRepresentation,
} from "../../../src/shared/http/accept";

const OFFERED = [
  "text/html; charset=utf-8",
  "application/json; charset=utf-8",
  "text/markdown; charset=utf-8; variant=GFM",
];

describe("parseAcceptHeader", () => {
  test("empty / null → empty array", () => {
    expect(parseAcceptHeader(null)).toEqual([]);
    expect(parseAcceptHeader("")).toEqual([]);
  });

  test("parses single entry with default q=1", () => {
    const entries = parseAcceptHeader("text/html");
    expect(entries).toHaveLength(1);
    expect(entries[0]).toEqual({
      type: "text",
      subtype: "html",
      q: 1,
      specificity: 2,
    });
  });

  test("parses q-values", () => {
    const entries = parseAcceptHeader("text/html;q=0.9, text/markdown;q=0.8");
    expect(entries[0]!.q).toBe(0.9);
    expect(entries[1]!.q).toBe(0.8);
  });

  test("tolerates whitespace + casing", () => {
    const entries = parseAcceptHeader(" TEXT/HTML ; Q=0.5 ");
    expect(entries[0]).toEqual({
      type: "text",
      subtype: "html",
      q: 0.5,
      specificity: 2,
    });
  });

  test("assigns specificity correctly", () => {
    const entries = parseAcceptHeader("text/html, text/*, */*, *");
    expect(entries.map((e) => e.specificity)).toEqual([2, 1, 0, 0]);
  });

  test("clamps q out-of-range", () => {
    const entries = parseAcceptHeader("text/html;q=2, text/plain;q=-1");
    expect(entries[0]!.q).toBe(1);
    expect(entries[1]!.q).toBe(0);
  });
});

describe("pickRepresentation", () => {
  test("null header → first offered", () => {
    expect(pickRepresentation(null, OFFERED)).toBe(OFFERED[0]);
  });

  test("empty header → first offered", () => {
    expect(pickRepresentation("", OFFERED)).toBe(OFFERED[0]);
    expect(pickRepresentation("   ", OFFERED)).toBe(OFFERED[0]);
  });

  test("*/* → first offered", () => {
    expect(pickRepresentation("*/*", OFFERED)).toBe(OFFERED[0]);
  });

  test("exact match by subtype", () => {
    expect(pickRepresentation("text/markdown", OFFERED)).toBe(OFFERED[2]);
    expect(pickRepresentation("application/json", OFFERED)).toBe(OFFERED[1]);
    expect(pickRepresentation("text/html", OFFERED)).toBe(OFFERED[0]);
  });

  test("highest q wins", () => {
    expect(
      pickRepresentation(
        "text/html;q=0.5, text/markdown;q=0.9",
        OFFERED,
      ),
    ).toBe(OFFERED[2]);
  });

  test("specificity wins over broader type on ties", () => {
    // text/* matches html, markdown (both at q=1); application/json matches only itself.
    // text/html is the first offered, tied at specificity 2, so it wins.
    expect(pickRepresentation("text/html, text/*", OFFERED)).toBe(OFFERED[0]);
  });

  test("q=0 excludes an offered type even when wildcards match", () => {
    expect(
      pickRepresentation(
        "*/*, text/html;q=0",
        OFFERED,
      ),
    ).not.toBe(OFFERED[0]);
  });

  test("no match → null", () => {
    expect(pickRepresentation("application/xml", OFFERED)).toBe(null);
    expect(pickRepresentation("image/png", OFFERED)).toBe(null);
  });

  test("type wildcard matches same top-level type", () => {
    expect(pickRepresentation("text/*", OFFERED)).toBe(OFFERED[0]);
  });

  test("browser-typical Accept prefers html", () => {
    const browser =
      "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8";
    expect(pickRepresentation(browser, OFFERED)).toBe(OFFERED[0]);
  });

  test("agent-typical Accept prefers markdown", () => {
    expect(
      pickRepresentation(
        "text/markdown, text/html;q=0.5",
        OFFERED,
      ),
    ).toBe(OFFERED[2]);
  });

  test("ordering of offered breaks q-ties", () => {
    // All three tied at q=1 via */*; first offered wins.
    expect(pickRepresentation("*/*", OFFERED)).toBe(OFFERED[0]);
  });

  test("empty offered → null", () => {
    expect(pickRepresentation("text/html", [])).toBe(null);
  });
});
