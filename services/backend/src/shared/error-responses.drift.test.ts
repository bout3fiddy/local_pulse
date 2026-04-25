/**
 * Every 4xx/5xx response emitted from backend routes, middleware, or
 * service-layer error classes must go through `simpleError` /
 * `codedError` / `validationError` / `structuredError` (see
 * `./error-responses.ts`). Hand-rolled `c.json({ detail: ... }, ...)` or
 * `c.json({ error: ... }, ...)` literals drift away from the canonical
 * envelope defined in `libs/api-contracts/src/error/http-envelope.ts`.
 *
 * Middleware is in scope because `auth.ts` and `validate.ts` short-circuit
 * with envelopes before handlers run — same wire surface, same contract.
 *
 * The placeholder-phrase + code-allowlist scans extend the contract so
 * that error messages name the failure + recovery (no "Failed to X" /
 * "Internal server error" / "Not authenticated" placeholders) and
 * `code` strings ride a curated allowlist mirrored to the agent-facing
 * taxonomy in `services/backend/AGENTS.md` § Error message discipline.
 */

import { describe, expect, test } from "bun:test";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { BACKEND_ERROR_CODES } from "@localpulse/api-contracts";

const BACKEND_SRC = join(import.meta.dir, "..");
const SCAN_ROOTS = [
  join(BACKEND_SRC, "routes"),
  join(BACKEND_SRC, "middleware"),
  join(BACKEND_SRC, "services"),
  join(BACKEND_SRC, "shared"),
];

const HAND_ROLLED_DETAIL = /c\.json\(\s*\{\s*detail\s*:/;
const HAND_ROLLED_ERROR = /c\.json\(\s*\{\s*error\s*:/;

/**
 * Forbidden placeholder phrases — message strings that scream "error
 * happened" without naming the failure or the recovery. Every match is a
 * teaching gap.
 *
 * Two sets:
 *   1. Anchored phrases (`^...`) — fire on the first words of a message.
 *      Keeps prose like `"... retry safe in 30s — see logs"` legal as
 *      long as the message starts with something specific.
 *   2. CLI-invocation-syntax patterns (`localpulse <verb>`, `LP_TOKEN`)
 *      — fire anywhere in the message. Backend messages must be
 *      consumer-agnostic; the CLI's `emit/remedies.ts` is the only
 *      place that knows about CLI commands. The MCP tool-name pattern
 *      `localpulse.x.y` (dotted, not a CLI command) is not matched.
 */
const PLACEHOLDER_PHRASES: readonly RegExp[] = [
  /^Failed to /i,
  /^Internal server error/i,
  /^Not authenticated$/,
  /^Authentication unavailable$/,
  /^Missing Authorization header$/,
  /^Invalid Authorization header format/i,
  /^Invalid or expired token$/i,
  /localpulse [a-z]/,
  /\bLP_TOKEN\b/,
];

/**
 * Permitted `code` values — sourced from `error-codes.ts` so the
 * runtime allowlist stays in lockstep with the typed `BackendErrorCode`
 * union. Adding a new code: append to `BACKEND_ERROR_CODES` AND add a
 * row in `services/backend/AGENTS.md` § Error message discipline.
 */
const CODE_ALLOWLIST: readonly string[] = BACKEND_ERROR_CODES;

/**
 * Files whose JSDoc / inline examples mention helper calls or codes that
 * would otherwise trigger the placeholder/allowlist scans. The
 * `error-responses.ts` helpers file itself has illustrative examples in
 * its module header; excluding it keeps the documentation honest without
 * letting placeholder phrases slip through real call sites.
 */
const SKIP_FILES = new Set<string>([join(BACKEND_SRC, "shared", "error-responses.ts")]);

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
    if (SKIP_FILES.has(full)) continue;
    files.push(full);
  }
  return files;
}

interface CachedFile {
  readonly path: string;
  readonly text: string;
  readonly lines: readonly string[];
}

let cachedScannedFiles: readonly CachedFile[] | null = null;

function getScannedFiles(): readonly CachedFile[] {
  if (cachedScannedFiles !== null) return cachedScannedFiles;
  const out: CachedFile[] = [];
  for (const root of SCAN_ROOTS) {
    for (const path of listScannableFiles(root)) {
      const text = readFileSync(path, "utf8");
      out.push({ path, text, lines: text.split("\n") });
    }
  }
  cachedScannedFiles = out;
  return out;
}

function collectOffenders(pattern: RegExp) {
  const offenders: { path: string; line: number; text: string }[] = [];
  for (const { path, lines } of getScannedFiles()) {
    lines.forEach((text, idx) => {
      if (pattern.test(text)) {
        offenders.push({ path, line: idx + 1, text: text.trim() });
      }
    });
  }
  return offenders;
}

/**
 * Walk every helper-call site, parse the first string-literal argument
 * (and, for `codedError`, the second one too), and return them with file
 * + line context.
 *
 * Skips arguments that are NOT a string literal (e.g. `simpleError(msg)`
 * where `msg` is a variable). Those flow into the recipient via
 * variables / class fields whose source we can't statically resolve from
 * a regex; the upstream definitions are the responsibility of the
 * corresponding constants file (e.g. `shared/error-messages.ts`).
 *
 * Pattern: matches across line breaks for multi-line calls.
 */
const HELPER_CALL_RE =
  /(simpleError|codedError|structuredError)\(\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)(?:\s*,\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'))?/g;

interface HelperCall {
  readonly path: string;
  readonly line: number;
  readonly helper: "simpleError" | "codedError" | "structuredError";
  readonly firstArg: string;
  readonly secondArg: string | null;
}

function unquote(literal: string): string {
  // Strips the surrounding quote/backtick and unescapes \" / \' / \` /
  // \\ / \n / \t. Sufficient for our test assertions; we don't need a
  // full JS string-literal parser here.
  const inner = literal.slice(1, -1);
  return inner.replace(/\\(.)/g, (_, c: string) => {
    if (c === "n") return "\n";
    if (c === "t") return "\t";
    return c;
  });
}

function collectHelperCalls(): HelperCall[] {
  const calls: HelperCall[] = [];
  for (const { path, text } of getScannedFiles()) {
    // Build line offsets once per file so per-match line lookup is
    // O(log n) via binary search instead of re-splitting the prefix.
    const lineStarts: number[] = [0];
    for (let i = 0; i < text.length; i++) {
      if (text.charCodeAt(i) === 10 /* \n */) lineStarts.push(i + 1);
    }
    for (const m of text.matchAll(HELPER_CALL_RE)) {
      const offset = m.index ?? 0;
      // Binary search lineStarts for the largest start <= offset.
      let lo = 0;
      let hi = lineStarts.length - 1;
      while (lo < hi) {
        const mid = (lo + hi + 1) >>> 1;
        if (lineStarts[mid] <= offset) lo = mid;
        else hi = mid - 1;
      }
      const line = lo + 1;
      const helper = m[1] as HelperCall["helper"];
      const firstArg = unquote(m[2]);
      const secondArg = typeof m[3] === "string" ? unquote(m[3]) : null;
      calls.push({ path, line, helper, firstArg, secondArg });
    }
  }
  return calls;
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

  test("error helper call sites do not pass placeholder messages", () => {
    const calls = collectHelperCalls();
    const offenders: { path: string; line: number; message: string; helper: string }[] = [];
    for (const call of calls) {
      const trimmed = call.firstArg.trim();
      // For structuredError(code, details, message) — the FIRST arg is
      // the `code`, not the message. Skip the placeholder check here;
      // the third-arg message (when literal) flows in via a separate
      // detection path in production code.
      if (call.helper === "structuredError") continue;
      for (const re of PLACEHOLDER_PHRASES) {
        if (re.test(trimmed)) {
          offenders.push({
            path: call.path,
            line: call.line,
            message: trimmed,
            helper: call.helper,
          });
          break;
        }
      }
    }
    if (offenders.length > 0) {
      const formatted = offenders
        .map(
          ({ path, line, helper, message }) =>
            `  ${path}:${line}  ${helper}("${message.slice(0, 80)}${message.length > 80 ? "…" : ""}")`,
        )
        .join("\n");
      throw new Error(
        [
          "Placeholder error message found in a helper call site.",
          "Per `services/backend/AGENTS.md` § Error message discipline,",
          "every error message must (a) name the specific failure and",
          "(b) describe the next action the caller can take. Generic",
          "phrases like `Failed to X` or `Internal server error` are",
          "forbidden — name the operation, the dependency, and the recovery.",
          "",
          "Offenders:",
          formatted,
        ].join("\n"),
      );
    }
    expect(offenders).toHaveLength(0);
  });

  test("`codedError` and `structuredError` use only allowlisted code values", () => {
    const calls = collectHelperCalls();
    const offenders: { path: string; line: number; helper: string; code: string }[] = [];
    for (const call of calls) {
      let code: string | null = null;
      if (call.helper === "codedError") code = call.secondArg;
      else if (call.helper === "structuredError") code = call.firstArg;
      else continue;
      if (code === null) continue;
      if (!CODE_ALLOWLIST.includes(code)) {
        offenders.push({
          path: call.path,
          line: call.line,
          helper: call.helper,
          code,
        });
      }
    }
    if (offenders.length > 0) {
      const formatted = offenders
        .map(
          ({ path, line, helper, code }) =>
            `  ${path}:${line}  ${helper}(... code: "${code}")`,
        )
        .join("\n");
      throw new Error(
        [
          "Unallowlisted `code` value used in an error helper.",
          "Add the new code to BOTH:",
          "  1. `CODE_ALLOWLIST` in this file.",
          "  2. The taxonomy table in `services/backend/AGENTS.md` §",
          "     Error message discipline.",
          "Both updates ship in the same commit. The taxonomy table is",
          "the agent-facing contract; the allowlist is the CI gate.",
          "",
          "Offenders:",
          formatted,
        ].join("\n"),
      );
    }
    expect(offenders).toHaveLength(0);
  });
});
