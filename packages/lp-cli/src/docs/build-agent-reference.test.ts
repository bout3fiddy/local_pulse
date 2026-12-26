import { describe, expect, it } from "bun:test";

import { buildAgentReference } from "./build-agent-reference";
import { EXIT_CODES } from "./flags";

describe("buildAgentReference", () => {
  it("renders every EXIT_CODES entry", () => {
    const ref = buildAgentReference();
    for (const entry of EXIT_CODES) {
      expect(ref).toContain(`${entry.code}=`);
    }
  });

  it("documents cities, events list, events show, and config", () => {
    const ref = buildAgentReference();
    expect(ref).toContain("localpulse cities");
    expect(ref).toContain("localpulse events list");
    expect(ref).toContain("localpulse events show");
    expect(ref).toContain("localpulse config");
    expect(ref).not.toContain("LP_TOKEN");
  });
});
