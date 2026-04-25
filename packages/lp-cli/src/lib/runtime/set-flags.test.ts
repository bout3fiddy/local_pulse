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

  it("falls through to string when JSON.parse fails", () => {
    expect(parseFieldValue("[not json")).toBe("[not json");
    expect(parseFieldValue("{broken")).toBe("{broken");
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
