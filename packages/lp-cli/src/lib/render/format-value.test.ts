import { describe, expect, it } from "bun:test";

import { displayValue, pluralize, safeText, truncate } from "./format-value";

describe("safeText (CWE-150 terminal escape neutralization)", () => {
  it("strips ESC, OSC, and CSI sequence start bytes", () => {
    expect(safeText("hello\x1b[31mRED\x1b[0m world")).toBe("hello[31mRED[0m world");
    expect(safeText("clip\x1b]52;c;BASE64\x07inject")).toBe("clip]52;c;BASE64inject");
  });

  it("removes the full ASCII control range except tab/LF/CR", () => {
    const malicious = "a\x00b\x07c\x08d\x0Be\x7Ff";
    expect(safeText(malicious)).toBe("abcdef");
  });

  it("preserves benign whitespace (tab, LF, CR)", () => {
    expect(safeText("a\tb\nc\rd")).toBe("a\tb\nc\rd");
  });

  it("is identity on plain text", () => {
    expect(safeText("Donker Dansen — Springtime")).toBe("Donker Dansen — Springtime");
  });

  it("strips control chars from a venue name attempting an OSC 52 clipboard injection", () => {
    // Realistic attack vector flagged by Corridor on 2026-04-27 review.
    const malicious = "Cool Venue\x1b]52;c;Zm9vYmFy\x07";
    expect(safeText(malicious)).toBe("Cool Venue]52;c;Zm9vYmFy");
  });
});

describe("displayValue", () => {
  it("returns JSON for arrays and objects (control chars escape into \\u00xx by JSON.stringify)", () => {
    const out = displayValue({ a: "line\x1bcontrol" });
    expect(out).toBe('{"a":"line\\u001bcontrol"}');
    expect(out).not.toContain("\x1b");
  });

  it("strips control chars from primitive strings", () => {
    expect(displayValue("plain\x1btext")).toBe("plaintext");
  });

  it("stringifies non-string primitives", () => {
    expect(displayValue(42)).toBe("42");
    expect(displayValue(true)).toBe("true");
  });
});

describe("truncate", () => {
  it("appends an ellipsis when over the limit", () => {
    expect(truncate("abcdefghij", 5)).toBe("ab...");
  });

  it("returns the input unchanged when within the limit", () => {
    expect(truncate("abc", 10)).toBe("abc");
  });
});

describe("pluralize", () => {
  it("singular for n === 1", () => {
    expect(pluralize(1, "draft")).toBe("1 draft");
  });

  it("plural otherwise", () => {
    expect(pluralize(0, "draft")).toBe("0 drafts");
    expect(pluralize(2, "draft")).toBe("2 drafts");
  });
});
