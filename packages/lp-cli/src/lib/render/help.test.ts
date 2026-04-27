import { describe, expect, it } from "bun:test";

import { colorizeHelp } from "./help";
import { makeStyles } from "./styles";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("colorizeHelp", () => {
  it("returns input verbatim when styles are monochrome", () => {
    const text = `Usage: localpulse foo

Commands:
  bar  Do bar
  baz  Do baz

Examples:
  localpulse foo bar`;
    expect(colorizeHelp(text, STYLES_OFF)).toBe(text);
  });

  it("wraps known section headers with ANSI when styles enabled", () => {
    const text = "Commands:\n  foo  bar";
    const out = colorizeHelp(text, STYLES_ON);
    expect(out).toContain("\x1b[");
    expect(out).toContain("Commands:");
  });

  it("wraps the Usage: prefix on the first line", () => {
    const text = "Usage: localpulse foo bar";
    const out = colorizeHelp(text, STYLES_ON);
    // The prefix gets wrapped; the rest of the line remains plain.
    expect(out).toMatch(/\x1b\[[^m]*mUsage: /);
    expect(out).toContain("localpulse foo bar");
  });

  it("does not match a literal 'Commands:' inline in a paragraph", () => {
    const text = "Some text mentioning Commands: in the middle";
    expect(colorizeHelp(text, STYLES_ON)).toBe(text);
  });

  it("wraps backtick code spans", () => {
    const text = "Run `localpulse drafts lint` first.";
    const out = colorizeHelp(text, STYLES_ON);
    // Outer backticks survive; the inner span is wrapped with ANSI.
    expect(out).toMatch(/`\x1b\[[^m]*mlocalpulse drafts lint\x1b\[/);
    expect(out.endsWith(" first.")).toBe(true);
  });

  it("does not wrap backtick spans across newlines", () => {
    const text = "left `\nmiddle\n` right";
    const out = colorizeHelp(text, STYLES_ON);
    // Spans must be single-line; the multi-line span is left untouched.
    expect(out).toBe(text);
  });

  it("handles a realistic help block end-to-end", () => {
    const text = `Usage: localpulse drafts lint <file>

Arguments:
  <file>  Path to event JSON

Options:
  --tz <zone>  Timezone for date parsing

Examples:
  localpulse drafts lint event.json
  localpulse drafts lint event.json --tz Europe/Amsterdam

Exit codes:
  0  clean
  1  findings (audit_blocking)`;
    const out = colorizeHelp(text, STYLES_ON);
    // Section headers all colored.
    for (const label of ["Usage: ", "Arguments:", "Options:", "Examples:", "Exit codes:"]) {
      const before = out.indexOf(label);
      expect(before).toBeGreaterThan(-1);
      // The character immediately before the label must be either start-of-string,
      // newline, or part of an ANSI escape opening — i.e. the label is wrapped.
      const ansiOpen = "\x1b[";
      const surroundedByAnsi = out.slice(Math.max(0, before - 6), before).includes(ansiOpen);
      expect(surroundedByAnsi).toBe(true);
    }
    // Plain prose lines pass through.
    expect(out).toContain("Path to event JSON");
  });
});
