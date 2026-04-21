/**
 * Every 4xx/5xx response emitted from backend routes or middleware must
 * go through `simpleError` / `codedError` / `validationError` /
 * `structuredError` (see `./error-responses.ts`). Hand-rolled
 * `c.json({ detail: ... }, ...)` or `c.json({ error: ... }, ...)` literals
 * drift away from the canonical envelope defined in
 * `libs/api-contracts/src/error/http-envelope.ts`.
 *
 * Middleware is in scope because `auth.ts` and `validate.ts` short-circuit
 * with envelopes before handlers run — same wire surface, same contract.
 */

import { describe, expect, test } from "bun:test";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const BACKEND_SRC = join(import.meta.dir, "..");
const SCAN_ROOTS = [join(BACKEND_SRC, "routes"), join(BACKEND_SRC, "middleware")];

const HAND_ROLLED_DETAIL = /c\.json\(\s*\{\s*detail\s*:/;
const HAND_ROLLED_ERROR = /c\.json\(\s*\{\s*error\s*:/;

function listScannableFiles(dir: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      files.push(...listScannableFiles(full));
      continue;
    }
    if (!entry.endsWith(".ts")) continue;
    if (entry.endsWith(".test.ts")) continue;
    if (entry.endsWith(".drift.test.ts")) continue;
    files.push(full);
  }
  return files;
}

function collectOffenders(pattern: RegExp) {
  const offenders: { path: string; line: number; text: string }[] = [];
  for (const root of SCAN_ROOTS) {
    for (const file of listScannableFiles(root)) {
      const lines = readFileSync(file, "utf8").split("\n");
      lines.forEach((text, idx) => {
        if (pattern.test(text)) {
          offenders.push({ path: file, line: idx + 1, text: text.trim() });
        }
      });
    }
  }
  return offenders;
}

describe("error envelope drift", () => {
  test("no route or middleware file hand-rolls `c.json({ detail: ... })`", () => {
    const offenders = collectOffenders(HAND_ROLLED_DETAIL);
    if (offenders.length > 0) {
      const formatted = offenders
        .map(({ path, line, text }) => `  ${path}:${line}  ${text}`)
        .join("\n");
      throw new Error(
        [
          "Hand-rolled `{ detail: ... }` literal found in a route or middleware file.",
          "Use `simpleError(msg)` / `validationError(issues)` from",
          "`services/backend/src/shared/error-responses.ts` so the response",
          "parses with `ApiErrorEnvelopeSchema`.",
          "",
          "Offenders:",
          formatted,
        ].join("\n"),
      );
    }
    expect(offenders).toHaveLength(0);
  });

  test("no route or middleware file hand-rolls `c.json({ error: ... })`", () => {
    const offenders = collectOffenders(HAND_ROLLED_ERROR);
    if (offenders.length > 0) {
      const formatted = offenders
        .map(({ path, line, text }) => `  ${path}:${line}  ${text}`)
        .join("\n");
      throw new Error(
        [
          "Hand-rolled `{ error: ... }` literal found in a route or middleware file.",
          "Use `codedError(detail, code)` from",
          "`services/backend/src/shared/error-responses.ts` so the response",
          "parses with `ApiErrorEnvelopeSchema`.",
          "",
          "Offenders:",
          formatted,
        ].join("\n"),
      );
    }
    expect(offenders).toHaveLength(0);
  });
});
