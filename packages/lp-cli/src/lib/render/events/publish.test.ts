import { describe, expect, it } from "bun:test";

import { makeStyles } from "../styles";
import { formatPublishResult } from "./publish";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("formatPublishResult", () => {
  it("renders poster id, event url, and skips the duplicate note for fresh publishes", () => {
    const out = formatPublishResult({
      posterId: "p-1",
      fullEventUrl: "https://localpulse.nl/events/u/e/x",
      isDuplicate: false,
      styles: STYLES_OFF,
    });
    expect(out).toContain("Published: p-1");
    expect(out).toContain("Event: https://localpulse.nl/events/u/e/x");
    expect(out).not.toContain("Duplicate of an existing event");
  });

  it("includes the duplicate note when the publish dedupe-collided", () => {
    const out = formatPublishResult({
      posterId: "p-2",
      fullEventUrl: "https://localpulse.nl/events/u/e/y",
      isDuplicate: true,
      styles: STYLES_OFF,
    });
    expect(out).toContain("(Duplicate of an existing event — server returned the canonical URL.)");
  });

  it("emits ANSI when styles enabled", () => {
    expect(
      formatPublishResult({
        posterId: "p",
        fullEventUrl: "https://x.test",
        isDuplicate: false,
        styles: STYLES_ON,
      }),
    ).toContain("\x1b[");
  });
});
