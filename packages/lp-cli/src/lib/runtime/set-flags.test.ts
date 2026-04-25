import { describe, expect, it } from "bun:test";

import { parseFieldValue, parseSetFlags } from "./set-flags";

describe("parseFieldValue", () => {
  it("coerces true/false to boolean", () => {
    expect(parseFieldValue("true")).toBe(true);
    expect(parseFieldValue("false")).toBe(false);
  });

  it("coerces null literal to null", () => {
    expect(parseFieldValue("null")).toBeNull();
  });

  it("parses JSON arrays", () => {
    expect(parseFieldValue('["a","b"]')).toEqual(["a", "b"]);
  });

  it("parses JSON objects", () => {
    expect(parseFieldValue('{"k":1}')).toEqual({ k: 1 });
  });

  // WP-05: bracket-shaped values must be valid JSON. The earlier silent
  // fallback to string was a reward-hack vector — a malformed
  // `--set tags='[techno"]'` would silently store the literal string
  // instead of the array the user clearly intended. Now we throw.
  it("throws on bracket-shaped values that are NOT valid JSON", () => {
    expect(() => parseFieldValue("[not json")).toBe;
    expect(() => parseFieldValue("[not json]")).toThrow(/Invalid JSON/);
    expect(() => parseFieldValue("{broken}")).toThrow(/Invalid JSON/);
    expect(() => parseFieldValue("[1, 2,]")).toThrow(/Invalid JSON/);
    expect(() => parseFieldValue("{a: 1}")).toThrow(/Invalid JSON/);
  });

  it("non-bracket-shaped values that contain JSON-ish characters still pass as strings", () => {
    // Strings that don't begin/end with brackets are not interpreted as JSON.
    expect(parseFieldValue("[not json")).toBe("[not json");
    expect(parseFieldValue("{broken")).toBe("{broken");
    expect(parseFieldValue("partial[arr]")).toBe("partial[arr]");
  });

  it("error message names the offending key", () => {
    expect(() => parseFieldValue("[1,]", "tags")).toThrow(/--set tags=/);
  });

  it("leaves plain strings untouched (including numeric-looking)", () => {
    expect(parseFieldValue("hello")).toBe("hello");
    expect(parseFieldValue("42")).toBe("42");
    expect(parseFieldValue("")).toBe("");
  });
});

describe("parseSetFlags", () => {
  it("splits on first = only (values may contain =)", () => {
    const out = parseSetFlags(["url=https://x.test/?a=1"]);
    expect(out.url).toBe("https://x.test/?a=1");
  });

  it("accumulates multiple pairs", () => {
    const out = parseSetFlags(["title=Hello", "is_sold_out=true"]);
    expect(out).toEqual({ title: "Hello", is_sold_out: true });
  });

  it("throws on missing = separator", () => {
    expect(() => parseSetFlags(["no-equals"])).toThrow(/Invalid --set format/);
  });

  it("throws on empty key", () => {
    expect(() => parseSetFlags(["=value"])).toThrow(/Empty key/);
  });

  it("trims whitespace around key but preserves value verbatim", () => {
    const out = parseSetFlags(["  title =  Hello "]);
    expect(out).toEqual({ title: "  Hello " });
  });
});
