/**
 * CLI-token plaintext-parser tests. DB-dependent validation (expiry, scope,
 * hash compare) is covered by integration tests that run against a live
 * Postgres; here we pin the pure parsing surface.
 */

import { describe, expect, test } from "bun:test";

import {
  CliTokenAuthError,
  hashTokenSecret,
  isCliPlaintextToken,
  parsePlaintextCliToken,
} from "../../src/auth/cli-token";

const VALID_UUID = "550e8400-e29b-41d4-a716-446655440000";

describe("isCliPlaintextToken", () => {
  test("true for lp_cli_ prefix", () => {
    expect(isCliPlaintextToken(`lp_cli_${VALID_UUID}_abc`)).toBe(true);
  });

  test("true for lp_mcp_ prefix (legacy alias)", () => {
    expect(isCliPlaintextToken(`lp_mcp_${VALID_UUID}_abc`)).toBe(true);
  });

  test("false for Hanko-style JWT", () => {
    expect(isCliPlaintextToken("eyJhbGc.eyJzdWI.sig")).toBe(false);
  });

  test("false for unprefixed string", () => {
    expect(isCliPlaintextToken("not-a-token")).toBe(false);
  });
});

describe("parsePlaintextCliToken", () => {
  test("parses uuid + secret", () => {
    const parsed = parsePlaintextCliToken(`lp_cli_${VALID_UUID}_secret-value`);
    expect(parsed.tokenId).toBe(VALID_UUID);
    expect(parsed.secret).toBe("secret-value");
  });

  test("accepts lp_mcp_ legacy prefix", () => {
    const parsed = parsePlaintextCliToken(`lp_mcp_${VALID_UUID}_v`);
    expect(parsed.tokenId).toBe(VALID_UUID);
    expect(parsed.secret).toBe("v");
  });

  test("rejects non-UUID id", () => {
    expect(() =>
      parsePlaintextCliToken("lp_cli_notauuid_secret"),
    ).toThrow(CliTokenAuthError);
  });

  test("rejects missing secret", () => {
    expect(() =>
      parsePlaintextCliToken(`lp_cli_${VALID_UUID}_`),
    ).toThrow(CliTokenAuthError);
  });

  test("rejects missing prefix", () => {
    expect(() =>
      parsePlaintextCliToken(`${VALID_UUID}_secret`),
    ).toThrow(CliTokenAuthError);
  });
});

describe("hashTokenSecret", () => {
  test("sha-256 hex of the secret", () => {
    // Pin a single known value to catch accidental algo changes.
    expect(hashTokenSecret("abc")).toBe(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
  });
});
