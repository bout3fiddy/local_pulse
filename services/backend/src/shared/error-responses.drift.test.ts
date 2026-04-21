/**
 * WP-09 drift test.
 *
 * Every 4xx/5xx response in `services/backend/src/routes/` must go through
 * `simpleError` / `codedError` / `validationError` / `structuredError`
 * (see `./error-responses.ts`). Hand-rolled `c.json({ detail: ... }, ...)`
 * or `c.json({ error: ... }, ...)` literals drift away from the canonical
 * envelope defined in `libs/api-contracts/src/error/http-envelope.ts`.
 *
 * This test scans every `*.ts` file under `routes/` and fails if it
 * finds either pattern. Adding a new route file with hand-rolled error
 * envelopes will flip this red until the call site is rewritten to use
 * the helper.
 */

import { describe, expect, test } from "bun:test";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const ROUTES_DIR = join(import.meta.dir, "..", "routes");

const HAND_ROLLED_DETAIL = /c\.json\(\s*\{\s*detail\s*:/;
const HAND_ROLLED_ERROR = /c\.json\(\s*\{\s*error\s*:/;

function listRouteFiles(dir: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      files.push(...listRouteFiles(full));
      continue;
    }
    if (!entry.endsWith(".ts")) continue;
    if (entry.endsWith(".test.ts")) continue;
    if (entry.endsWith(".drift.test.ts")) continue;
    files.push(full);
  }
  return files;
}

describe("error envelope drift", () => {
  test("no route file hand-rolls `c.json({ detail: ... })`", () => {
    const offenders: { path: string; line: number; text: string }[] = [];
    for (const file of listRouteFiles(ROUTES_DIR)) {
      const lines = readFileSync(file, "utf8").split("\n");
      lines.forEach((text, idx) => {
        if (HAND_ROLLED_DETAIL.test(text)) {
          offenders.push({ path: file, line: idx + 1, text: text.trim() });
        }
      });
    }
    if (offenders.length > 0) {
      const formatted = offenders
        .map(({ path, line, text }) => `  ${path}:${line}  ${text}`)
        .join("\n");
      throw new Error(
        [
          "Hand-rolled `{ detail: ... }` literal found in a route file.",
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

  test("no route file hand-rolls `c.json({ error: ... })`", () => {
    const offenders: { path: string; line: number; text: string }[] = [];
    for (const file of listRouteFiles(ROUTES_DIR)) {
      const lines = readFileSync(file, "utf8").split("\n");
      lines.forEach((text, idx) => {
        if (HAND_ROLLED_ERROR.test(text)) {
          offenders.push({ path: file, line: idx + 1, text: text.trim() });
        }
      });
    }
    if (offenders.length > 0) {
      const formatted = offenders
        .map(({ path, line, text }) => `  ${path}:${line}  ${text}`)
        .join("\n");
      throw new Error(
        [
          "Hand-rolled `{ error: ... }` literal found in a route file.",
          "Use `codedError(code, detail)` from",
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
