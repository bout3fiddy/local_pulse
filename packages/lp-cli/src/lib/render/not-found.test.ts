import { describe, expect, it } from "bun:test";

import { formatHumanEventNotFoundBlock } from "./not-found";
import { MONOCHROME } from "./styles";

describe("formatHumanEventNotFoundBlock", () => {
  it("names the poster ID and points at events list", () => {
    const out = formatHumanEventNotFoundBlock("abc-123", MONOCHROME);
    expect(out).toContain("abc-123");
    expect(out).toContain("localpulse events list --json");
    expect(out).toContain("Exit code 6.");
  });
});
