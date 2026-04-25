/**
 * Coverage drift test: every backend `code` value in
 * `BACKEND_ERROR_CODES` (canonical taxonomy in `@localpulse/api-contracts`)
 * MUST have a matching remedy entry in this folder's `remedies.ts`.
 *
 * Failure mode caught here: a backend dev appends a new code to
 * `BACKEND_ERROR_CODES` without registering the matching CLI remedy.
 * Agents would then receive a backend `code` value the CLI doesn't know
 * how to dispatch on, and the classifier would fall back to bare
 * httpStatus mapping — losing the structured-code path.
 */

import { describe, expect, test } from "bun:test";

import { BACKEND_ERROR_CODES } from "@localpulse/api-contracts";

import { knownBackendCodes, lookupRemedy } from "./remedies";

describe("CLI remedy coverage", () => {
  test("every backend code has a CLI remedy", () => {
    const remedies = new Set(knownBackendCodes());
    const missing = BACKEND_ERROR_CODES.filter((code) => !remedies.has(code));
    expect(missing).toEqual([]);
  });

  test("every CLI remedy targets a known backend code", () => {
    const allowed = new Set<string>(BACKEND_ERROR_CODES);
    const stale = knownBackendCodes().filter((code) => !allowed.has(code));
    expect(stale).toEqual([]);
  });

  test("lookupRemedy returns null for unknown codes", () => {
    expect(lookupRemedy("definitely_not_a_real_code")).toBeNull();
  });
});
