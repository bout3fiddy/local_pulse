import { describe, expect, it } from "bun:test";

import { BACKEND_ERROR_CODES } from "@localpulse/api-contracts";

import { knownBackendCodes, lookupRemedy } from "./remedies";

describe("CLI remedy coverage", () => {
  it("covers every code in BACKEND_ERROR_CODES", () => {
    const known = new Set(knownBackendCodes());
    for (const code of BACKEND_ERROR_CODES) {
      expect(known.has(code)).toBe(true);
    }
  });

  it("maps event_not_found and poster_not_found to localpulse events list", () => {
    const ctx = { details: undefined, httpStatus: 404, retryAfterSeconds: null };
    for (const code of ["poster_not_found", "event_not_found"] as const) {
      const next = lookupRemedy(code)!.nextAction(ctx) as {
        diagnostic_command?: string;
      };
      expect(next.diagnostic_command).toBe("localpulse events list --json");
    }
  });

  it("maps city_not_found to localpulse cities", () => {
    const ctx = { details: undefined, httpStatus: 404, retryAfterSeconds: null };
    const next = lookupRemedy("city_not_found")!.nextAction(ctx) as {
      diagnostic_command?: string;
    };
    expect(next.diagnostic_command).toBe("localpulse cities --json");
  });
});
