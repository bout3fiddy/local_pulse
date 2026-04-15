import { describe, expect, it } from "bun:test";

import { isLikelyCliToken } from "./token";

describe("token", () => {
  it("accepts current cli token format", () => {
    expect(
      isLikelyCliToken("lp_cli_11111111-1111-4111-8111-111111111111_secret"),
    ).toBe(true);
  });

  it("rejects legacy mcp token format", () => {
    expect(
      isLikelyCliToken("lp_mcp_11111111-1111-4111-8111-111111111111_secret"),
    ).toBe(false);
  });
});
