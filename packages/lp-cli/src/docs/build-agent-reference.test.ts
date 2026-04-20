import { describe, expect, it } from "bun:test";

import { buildAgentReference } from "./build-agent-reference";
import { EXIT_CODES } from "./flags";

describe("buildAgentReference exit-code table", () => {
  // Regression (Bugbot Medium + Codex P2 on PR #127): the exit-code line
  // was a hardcoded string that covered 0-4, silently omitting 5
  // (duplicate_event) and 6 (not_found / draft_not_found). Agents parsing
  // the Copy-Reference payload treated those new exits as unknown and
  // could fall back to incorrect retry/substitution behavior. Derive the
  // line from EXIT_CODES so drift is impossible.
  it("renders every EXIT_CODES entry so drift is impossible", () => {
    const ref = buildAgentReference();
    for (const entry of EXIT_CODES) {
      expect(ref).toContain(`${entry.code}=`);
    }
  });

  it("includes exit code 6 (anti-substitution guard for draft_not_found)", () => {
    const ref = buildAgentReference();
    // Exit 6 is the linchpin of the not-found anti-substitution contract —
    // an agent that does not know about it will guess a different draft ID.
    expect(ref).toContain("6=");
  });

  it("includes exit code 5 (duplicate_event do-not-retry marker)", () => {
    const ref = buildAgentReference();
    expect(ref).toContain("5=");
  });
});
