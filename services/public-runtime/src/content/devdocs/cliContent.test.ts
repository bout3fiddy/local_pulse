import { describe, expect, it } from "vitest";
import { COMMANDS, refCommandIdFromSection, refCommandSectionId } from "./cliContent";

describe("cliContent read-only command helpers", () => {
  it("round-trips command ids through section ids", () => {
    for (const cmd of COMMANDS.filter((c) => c.id !== "root")) {
      const sectionId = refCommandSectionId(cmd.id);
      expect(refCommandIdFromSection(sectionId)).toBe(cmd.id);
    }
  });

  it("excludes write and search commands", () => {
    const ids = COMMANDS.map((c) => c.id);
    expect(ids).toContain("cities");
    expect(ids).toContain("events.list");
    expect(ids).toContain("events.show");
    expect(ids).toContain("config");
    expect(ids).not.toContain("events.publish");
    expect(ids).not.toContain("events.search");
    expect(ids).not.toContain("auth");
  });
});
