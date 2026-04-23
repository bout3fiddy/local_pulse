import { describe, expect, it } from "bun:test";

import { isLikelyCliToken } from "./token";

describe("isLikelyCliToken", () => {
  it("accepts lp_cli_ prefix", () => {
    expect(
      isLikelyCliToken("lp_cli_11111111-1111-4111-8111-111111111111_secret"),
    ).toBe(true);
  });

  it("accepts lp_mcp_ prefix (regression — auth login error copy advertises both)", () => {
    expect(
      isLikelyCliToken("lp_mcp_11111111-1111-4111-8111-111111111111_secret"),
    ).toBe(true);
  });

  it("rejects unknown prefixes", () => {
    expect(
      isLikelyCliToken("lp_foo_11111111-1111-4111-8111-111111111111_secret"),
    ).toBe(false);
  });

  it("rejects tokens without a trailing secret", () => {
    expect(
      isLikelyCliToken("lp_cli_11111111-1111-4111-8111-111111111111_"),
    ).toBe(false);
  });
});
