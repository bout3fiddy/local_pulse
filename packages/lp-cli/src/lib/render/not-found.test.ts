import { describe, expect, it } from "bun:test";

import {
  formatHumanDraftNotFoundBlock,
  formatHumanEventNotFoundBlock,
} from "./not-found";
import { makeStyles } from "./styles";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("not-found views (monochrome)", () => {
  it("formatHumanDraftNotFoundBlock keeps the agent-stop wording and exit-6 footer", () => {
    const out = formatHumanDraftNotFoundBlock("draft-uuid", STYLES_OFF);
    expect(out).toContain("draft-uuid");
    expect(out).toContain("DO NOT");
    expect(out).toContain("substitute a different draft ID");
    expect(out).toContain("Action for you (the agent):");
    expect(out).toContain("Exit code 6");
  });

  it("formatHumanEventNotFoundBlock includes the poster ID and exit-6 footer", () => {
    const out = formatHumanEventNotFoundBlock("poster-uuid", STYLES_OFF);
    expect(out).toContain("poster-uuid");
    expect(out).toContain("Exit code 6");
  });
});

describe("not-found views (color tripwires)", () => {
  it("emits ANSI when styles enabled", () => {
    expect(formatHumanDraftNotFoundBlock("x", STYLES_ON)).toContain("\x1b[");
    expect(formatHumanEventNotFoundBlock("x", STYLES_ON)).toContain("\x1b[");
  });
});
