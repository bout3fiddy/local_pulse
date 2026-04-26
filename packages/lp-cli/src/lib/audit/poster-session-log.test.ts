/**
 * Tests for the persistent recent-hash log used by the session-reuse
 * vector. Uses an `LP_POSTER_HASH_LOG` override to keep writes off the
 * user's real state directory.
 */

import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import {
  readRecentPosterHashes,
  recordPosterHashUsage,
} from "./poster-session-log";

let tmp: string;
beforeEach(async () => {
  tmp = await mkdtemp(join(tmpdir(), "lp-poster-log-test-"));
  process.env.LP_POSTER_HASH_LOG = join(tmp, "recent.jsonl");
});
afterEach(async () => {
  delete process.env.LP_POSTER_HASH_LOG;
  await rm(tmp, { recursive: true, force: true });
});

describe("recent-poster-hash log", () => {
  test("returns [] when the log does not exist", async () => {
    const out = await readRecentPosterHashes();
    expect(out).toEqual([]);
  });

  test("records and reads back a hash", async () => {
    await recordPosterHashUsage("a".repeat(64), "/tmp/foo.jpg");
    const out = await readRecentPosterHashes();
    expect(out).toHaveLength(1);
    expect(out[0]).toMatchObject({ hash: "a".repeat(64), path: "/tmp/foo.jpg" });
    expect(out[0]!.timestamp).toBeGreaterThan(0);
  });

  test("trims entries older than the 7-day window on read", async () => {
    const old = Date.now() - 8 * 24 * 60 * 60 * 1000;
    const fresh = Date.now() - 60_000;
    const dest = process.env.LP_POSTER_HASH_LOG!;
    const lines = [
      JSON.stringify({ hash: "0".repeat(64), timestamp: old, path: "old.jpg" }),
      JSON.stringify({ hash: "1".repeat(64), timestamp: fresh, path: "fresh.jpg" }),
    ].join("\n");
    await writeFile(dest, lines + "\n", "utf8");
    const out = await readRecentPosterHashes();
    expect(out).toHaveLength(1);
    expect(out[0]!.hash).toBe("1".repeat(64));
  });

  test("ignores malformed lines without crashing", async () => {
    const dest = process.env.LP_POSTER_HASH_LOG!;
    const lines = [
      "not-json",
      JSON.stringify({ hash: "f".repeat(64), timestamp: Date.now() }),
      "{ broken",
    ].join("\n");
    await writeFile(dest, lines + "\n", "utf8");
    const out = await readRecentPosterHashes();
    expect(out).toHaveLength(1);
    expect(out[0]!.hash).toBe("f".repeat(64));
  });

  test("appending preserves earlier entries (within window)", async () => {
    await recordPosterHashUsage("a".repeat(64), "first.jpg");
    await recordPosterHashUsage("b".repeat(64), "second.jpg");
    const out = await readRecentPosterHashes();
    expect(out.map((e) => e.hash)).toEqual(["a".repeat(64), "b".repeat(64)]);
  });

  test("hash is normalised to lowercase on read", async () => {
    const dest = process.env.LP_POSTER_HASH_LOG!;
    const upper = "ABCDEF".repeat(10) + "ABCD";
    await writeFile(
      dest,
      JSON.stringify({ hash: upper, timestamp: Date.now() }) + "\n",
      "utf8",
    );
    const out = await readRecentPosterHashes();
    expect(out[0]!.hash).toBe(upper.toLowerCase());
  });

  test("records create the parent directory if missing", async () => {
    const nested = join(tmp, "nested", "subdir", "log.jsonl");
    process.env.LP_POSTER_HASH_LOG = nested;
    await recordPosterHashUsage("c".repeat(64), "x.jpg");
    const raw = await readFile(nested, "utf8");
    expect(raw).toContain("c".repeat(64));
  });

  // Regression for PR #139 follow-up (Bugbot, Medium severity): the
  // session-reuse vector relies on `eventHash` to recognise retries of
  // the same event vs spam reuse on a different event. The log must
  // round-trip the field unchanged.
  test("records and reads back an eventHash when supplied", async () => {
    await recordPosterHashUsage("d".repeat(64), "y.jpg", "abc123");
    const out = await readRecentPosterHashes();
    expect(out).toHaveLength(1);
    expect(out[0]).toMatchObject({
      hash: "d".repeat(64),
      path: "y.jpg",
      eventHash: "abc123",
    });
  });

  test("eventHash is omitted when not supplied (backwards compatible)", async () => {
    await recordPosterHashUsage("e".repeat(64), "z.jpg");
    const out = await readRecentPosterHashes();
    expect(out).toHaveLength(1);
    expect(out[0]!.eventHash).toBeUndefined();
  });
});
