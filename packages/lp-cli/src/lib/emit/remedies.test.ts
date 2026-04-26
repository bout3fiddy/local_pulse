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

  // Regression for PR #139 follow-up (Codex P2): the root verbs
  // `localpulse search` / `localpulse publish` / `localpulse edit` were
  // hard-removed in 0.12.0 and the runtime now throws when an agent
  // dispatches on them. Diagnostic commands referenced from
  // `next_action.diagnostic_command` MUST therefore use the noun-verb
  // form (`localpulse events search`, …) so the advertised recovery
  // path runs instead of immediately failing with a usage error.
  describe("diagnostic_command uses noun-verb syntax (no retired root verbs)", () => {
    const ctx = { details: undefined, httpStatus: 404, retryAfterSeconds: null };

    test("poster_not_found / event_not_found point at `localpulse events search`", () => {
      for (const code of ["poster_not_found", "event_not_found"] as const) {
        const remedy = lookupRemedy(code)!;
        const next = remedy.nextAction(ctx) as { diagnostic_command?: string };
        expect(next.diagnostic_command).toBe("localpulse events search");
      }
    });

    test("no diagnostic_command names a retired root verb", () => {
      const offenders: string[] = [];
      for (const code of knownBackendCodes()) {
        const remedy = lookupRemedy(code)!;
        const next = remedy.nextAction(ctx) as { diagnostic_command?: string };
        const cmd = next.diagnostic_command;
        if (typeof cmd !== "string") continue;
        if (/^localpulse (?:search|publish|edit)(?:\b|$)/.test(cmd)) {
          offenders.push(`${code} → ${cmd}`);
        }
      }
      expect(offenders).toEqual([]);
    });
  });
});
