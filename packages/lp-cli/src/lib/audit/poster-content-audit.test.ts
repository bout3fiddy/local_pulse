/**
 * Unit + integration tests for the poster-content audit.
 *
 * Coverage:
 *   - Pure-vector behaviour (size, hash, dimension, aspect, reuse).
 *   - Composition: dominant reason + floor selection.
 *   - The two incident-replay fixtures fail and the good-poster /
 *     boundary fixtures pass.
 *   - Header parsing: `readImageDimensions` for JPEG / PNG / GIF / WebP.
 */

import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { MEDIA_POLICY } from "@localpulse/api-contracts";

import {
  auditPosterContent,
  computeEventHash,
  readImageDimensions,
  resolvePosterFile,
  type ResolvedPosterFile,
} from "./poster-content-audit";
import { isKnownPlaceholderHash } from "./poster-placeholder-hashes";

const FIXTURE_DIR = "test-fixtures/posters";
const TINY_GRAYSCALE = `${FIXTURE_DIR}/tiny-grayscale.jpg`;
const SMALL_GRAYSCALE = `${FIXTURE_DIR}/small-grayscale.jpg`;
const GOOD_POSTER = `${FIXTURE_DIR}/good-poster.jpg`;
const BOUNDARY_IMAGE = `${FIXTURE_DIR}/boundary-image.jpg`;

let logTmpDir: string;
beforeAll(async () => {
  // Override the persistent recent-hash log path so tests don't write
  // into the user's `~/.local/state` directory.
  logTmpDir = await mkdtemp(join(tmpdir(), "lp-poster-log-"));
  process.env.LP_POSTER_HASH_LOG = join(logTmpDir, "recent.jsonl");
});
afterAll(async () => {
  delete process.env.LP_POSTER_HASH_LOG;
  if (logTmpDir) await rm(logTmpDir, { recursive: true, force: true });
});

describe("readImageDimensions", () => {
  test("parses JPEG headers", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    expect(readImageDimensions(resolved.bytes)).toEqual({ width: 1200, height: 1800 });
  });

  test("parses tiny / small grayscale JPEG headers", async () => {
    const tiny = await resolvePosterFile(TINY_GRAYSCALE, true);
    const small = await resolvePosterFile(SMALL_GRAYSCALE, true);
    expect(readImageDimensions(tiny.bytes)).toEqual({ width: 200, height: 200 });
    expect(readImageDimensions(small.bytes)).toEqual({ width: 400, height: 600 });
  });

  test("parses a synthetic PNG IHDR", () => {
    // Crafted PNG: signature + IHDR(800x600).
    const bytes = new Uint8Array([
      0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, // PNG signature
      0x00, 0x00, 0x00, 0x0d, 0x49, 0x48, 0x44, 0x52, // IHDR length + tag
      0x00, 0x00, 0x03, 0x20, // width 800
      0x00, 0x00, 0x02, 0x58, // height 600
      0, 0, 0, 0, 0, 0, 0, 0,
    ]);
    expect(readImageDimensions(bytes)).toEqual({ width: 800, height: 600 });
  });

  test("parses a synthetic GIF89a header", () => {
    const bytes = new Uint8Array([
      0x47, 0x49, 0x46, 0x38, 0x39, 0x61, // GIF89a
      0x40, 0x01, 0x90, 0x01, // 320 wide, 400 tall (LE)
      0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ]);
    expect(readImageDimensions(bytes)).toEqual({ width: 320, height: 400 });
  });

  test("returns null for truncated or unrecognised bytes", () => {
    expect(readImageDimensions(new Uint8Array([0xff]))).toBeNull();
    expect(readImageDimensions(new Uint8Array(64).fill(0))).toBeNull();
  });
});

describe("auditPosterContent — pure vectors", () => {
  test("vector 1 fires on a tiny grayscale JPEG (file_size_floor)", async () => {
    const resolved = await resolvePosterFile(TINY_GRAYSCALE, true);
    const result = await auditPosterContent([resolved]);
    expect(result.findings.some((f) => f.vector === "file_size_floor")).toBe(true);
    const sizeFinding = result.findings.find((f) => f.vector === "file_size_floor")!;
    expect(sizeFinding.observed).toBe(resolved.bytes.byteLength);
    expect(sizeFinding.minimum).toBe(MEDIA_POLICY.minImageBytes);
  });

  test("vector 2 fires on a known-placeholder hash (placeholder_hash)", async () => {
    const resolved = await resolvePosterFile(TINY_GRAYSCALE, true);
    expect(isKnownPlaceholderHash(resolved.sha256Hex)).toBe(true);
    const result = await auditPosterContent([resolved]);
    expect(result.findings.some((f) => f.vector === "placeholder_hash")).toBe(true);
  });

  test("vector 3 fires on a 200×200 image (dimension_floor)", async () => {
    const resolved = await resolvePosterFile(TINY_GRAYSCALE, true);
    const result = await auditPosterContent([resolved]);
    const dimFinding = result.findings.find((f) => f.vector === "dimension_floor");
    expect(dimFinding).toBeDefined();
    expect(dimFinding!.width).toBe(200);
    expect(dimFinding!.height).toBe(200);
  });

  test("vector 3 also fires on a 400×600 image (short side 400 < 600)", async () => {
    const resolved = await resolvePosterFile(SMALL_GRAYSCALE, true);
    const result = await auditPosterContent([resolved]);
    const dimFinding = result.findings.find((f) => f.vector === "dimension_floor");
    expect(dimFinding).toBeDefined();
    expect(dimFinding!.width).toBe(400);
  });

  test("vector 4 (aspect_ratio) does NOT fire on 200×200 or 400×600 (in-bounds aspect)", async () => {
    const tiny = await resolvePosterFile(TINY_GRAYSCALE, true);
    const small = await resolvePosterFile(SMALL_GRAYSCALE, true);
    for (const resolved of [tiny, small]) {
      const result = await auditPosterContent([resolved]);
      expect(result.findings.some((f) => f.vector === "aspect_ratio")).toBe(false);
    }
  });

  // Lint must enforce the same 20 MB upper bound the publish endpoint
  // enforces, so "lint clean" implies "publishable".
  test("vector 2 (file_size_ceiling) fires above the 20 MB image cap", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    // Synthesise an oversized payload by inflating the bytes buffer.
    const oversized: ResolvedPosterFile = {
      ...resolved,
      bytes: Buffer.alloc(MEDIA_POLICY.maxImageBytes + 1),
    };
    const result = await auditPosterContent([oversized]);
    expect(result.findings.some((f) => f.vector === "file_size_ceiling")).toBe(
      true,
    );
    expect(result.dominantReason).toBe("too_large");
  });

  test("vector 2 stays silent at exactly the 20 MB boundary", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const exact: ResolvedPosterFile = {
      ...resolved,
      bytes: Buffer.alloc(MEDIA_POLICY.maxImageBytes),
    };
    const result = await auditPosterContent([exact]);
    expect(result.findings.some((f) => f.vector === "file_size_ceiling")).toBe(
      false,
    );
  });

  test("vector 5 (session_reuse) fires when the same hash is in the recent log", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved], {
      recentHashes: [{ hash: resolved.sha256Hex, timestamp: Date.now(), path: "prior.jpg" }],
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(true);
  });

  test("vector 5 stays silent for the extra-media slot (only primary triggers)", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, false);
    const result = await auditPosterContent([resolved], {
      recentHashes: [{ hash: resolved.sha256Hex, timestamp: Date.now(), path: "prior.jpg" }],
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(false);
  });

  // Regression: a retry of `events publish` against the same event.json
  // + poster must NOT be blocked by session_reuse, because the
  // backend's `(user_email, primary_poster_sha256)` collision-reuse
  // path is the source of truth for retry idempotency. A spam pattern
  // (same poster on a different event) still fires.
  test("vector 5 skips session_reuse when prior eventHash matches (retry idempotency)", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const eventHash = "a".repeat(64);
    const result = await auditPosterContent([resolved], {
      recentHashes: [
        {
          hash: resolved.sha256Hex,
          timestamp: Date.now(),
          path: "prior.jpg",
          eventHash,
        },
      ],
      eventHash,
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(false);
  });

  test("vector 5 still fires when prior eventHash differs (spam reuse)", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved], {
      recentHashes: [
        {
          hash: resolved.sha256Hex,
          timestamp: Date.now(),
          path: "prior.jpg",
          eventHash: "a".repeat(64),
        },
      ],
      eventHash: "b".repeat(64),
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(true);
  });

  test("vector 5 fires for legacy log entries that pre-date eventHash", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved], {
      recentHashes: [
        { hash: resolved.sha256Hex, timestamp: Date.now(), path: "prior.jpg" },
      ],
      eventHash: "a".repeat(64),
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(true);
  });

  // When the prior log entry's path is the same on-disk file as the
  // current poster, this is a retry of the same file and must not block.
  test("vector 5 skips session_reuse when prior.path equals current path (self-reference)", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved], {
      recentHashes: [
        { hash: resolved.sha256Hex, timestamp: Date.now(), path: GOOD_POSTER },
      ],
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(false);
  });

  // When the cached prior hash no longer matches the on-disk bytes
  // at `prior.path`, the entry is stale and the apparent collision
  // is a phantom — skip.
  test("vector 5 skips session_reuse when the cached hash no longer matches the on-disk file (stale cache)", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    // Point `prior.path` at SMALL_GRAYSCALE — its on-disk hash differs
    // from `resolved.sha256Hex` (the cached value). The audit re-hashes
    // the prior file, sees the mismatch, and treats the entry as stale.
    const result = await auditPosterContent([resolved], {
      recentHashes: [
        {
          hash: resolved.sha256Hex,
          timestamp: Date.now(),
          path: SMALL_GRAYSCALE,
        },
      ],
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(false);
  });

  // The reuse check must walk every matching log entry: a single
  // stale entry up front cannot suppress the rule when a later
  // matching entry is still valid.
  test("vector 5 fires when the first matching entry is stale but a later one is valid", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved], {
      recentHashes: [
        // First entry: stale — its disk file hash differs from the cached one.
        {
          hash: resolved.sha256Hex,
          timestamp: Date.now(),
          path: SMALL_GRAYSCALE,
        },
        // Second entry: no path → cache verification cannot run, so
        // it counts as still-valid and triggers the finding.
        {
          hash: resolved.sha256Hex,
          timestamp: Date.now(),
        },
      ],
    });
    expect(result.findings.some((f) => f.vector === "session_reuse")).toBe(true);
  });
});

describe("computeEventHash", () => {
  test("is stable regardless of object key order", () => {
    const a = computeEventHash({ title: "T", venue: { name: "V", city: "C" } });
    const b = computeEventHash({ venue: { city: "C", name: "V" }, title: "T" });
    expect(a).toBe(b);
  });

  test("changes when content changes", () => {
    const a = computeEventHash({ title: "T1" });
    const b = computeEventHash({ title: "T2" });
    expect(a).not.toBe(b);
  });
});

describe("auditPosterContent — composition + happy path", () => {
  test("good-poster.jpg passes every blocking vector", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved]);
    expect(result.findings).toEqual([]);
    expect(result.dominantReason).toBeNull();
  });

  test("boundary-image.jpg (600×600) clears the dimension floor exactly", async () => {
    const resolved = await resolvePosterFile(BOUNDARY_IMAGE, true);
    const result = await auditPosterContent([resolved]);
    expect(result.findings.some((f) => f.vector === "dimension_floor")).toBe(false);
    expect(result.findings.some((f) => f.vector === "aspect_ratio")).toBe(false);
  });

  test("dominant reason ordering: placeholder_hash beats too_small", async () => {
    const resolved = await resolvePosterFile(TINY_GRAYSCALE, true);
    const result = await auditPosterContent([resolved]);
    expect(result.dominantReason).toBe("placeholder_hash");
  });

  test("dominant reason includes a `floor` payload for size violations", async () => {
    // Use a file that fails size but not placeholder hash by writing
    // throwaway bytes to a temp path (sha256 won't be in the blocklist).
    const tmpDir = await mkdtemp(join(tmpdir(), "lp-audit-"));
    const path = join(tmpDir, "tiny.jpg");
    // Minimal JPEG SOI + EOI markers so resolvePosterFile accepts it.
    const bytes = new Uint8Array([0xff, 0xd8, 0xff, 0xd9]);
    await writeFile(path, bytes);
    try {
      const resolved = await resolvePosterFile(path, true);
      const result = await auditPosterContent([resolved]);
      expect(result.dominantReason).toBe("too_small");
      expect(result.floor).toEqual({ bytes: MEDIA_POLICY.minImageBytes });
    } finally {
      await rm(tmpDir, { recursive: true, force: true });
    }
  });

  // Vector 5 (session reuse) is unconditional. The previous
  // `reusePosterReason` waiver was removed because a text reason is
  // reward-hackable. Recurring residencies must use unique poster
  // crops/dates per occurrence.
  test("session_reuse blocks unconditionally (no waiver flag)", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    const result = await auditPosterContent([resolved], {
      recentHashes: [{ hash: resolved.sha256Hex, timestamp: Date.now(), path: "prior.jpg" }],
    });
    const reuseFinding = result.findings.find((f) => f.vector === "session_reuse");
    expect(reuseFinding).toBeDefined();
    expect(reuseFinding!.message.toLowerCase()).not.toContain("dismissed");
    expect(reuseFinding!.action.toLowerCase()).not.toContain("--reuse-poster");
    expect(reuseFinding!.action.toLowerCase()).toContain("unique poster");
  });
});

describe("resolvePosterFile", () => {
  test("rejects unsupported extensions", async () => {
    expect(resolvePosterFile("README.md", true)).rejects.toThrow(
      /Unsupported media extension/,
    );
  });

  test("rejects missing files with a precise message", async () => {
    expect(resolvePosterFile("/nope/does/not/exist.jpg", true)).rejects.toThrow(
      /File not found/,
    );
  });

  test("resolves bytes + sha256 + media kind for an image", async () => {
    const resolved = await resolvePosterFile(GOOD_POSTER, true);
    expect(resolved.kind).toBe("image");
    expect(resolved.sha256Hex).toMatch(/^[0-9a-f]{64}$/);
    expect(resolved.bytes.byteLength).toBeGreaterThan(0);
    expect(resolved.isPrimary).toBe(true);
  });
});

describe("isKnownPlaceholderHash", () => {
  test("recognises the 2026-04-24 incident grayscale fixtures", async () => {
    const tiny = await resolvePosterFile(TINY_GRAYSCALE, true);
    const small = await resolvePosterFile(SMALL_GRAYSCALE, true);
    expect(isKnownPlaceholderHash(tiny.sha256Hex)).toBe(true);
    expect(isKnownPlaceholderHash(small.sha256Hex)).toBe(true);
  });

  test("ignores casing", () => {
    const upper =
      "6FD3B6EF23DB5963C8F9A193EF288C9E9765775B1BE306A6F6B1459548E11F31";
    expect(isKnownPlaceholderHash(upper)).toBe(true);
  });

  test("rejects unrelated digests", () => {
    expect(isKnownPlaceholderHash("0".repeat(64))).toBe(false);
  });
});
