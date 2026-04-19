/**
 * content hash + storage_path fallback.
 *
 * Parity with `publish_service.py:150-160`:
 *   - identical bytes → identical hex
 *   - null bytes → hash of storage_path string
 */

import { describe, expect, test } from "bun:test";
import { createHash } from "node:crypto";

import { computeContentHash, sha256Hex } from "../../../src/services/publish/hash";

function sha256(value: string | Uint8Array): string {
  const h = createHash("sha256");
  if (typeof value === "string") h.update(value);
  else h.update(value);
  return h.digest("hex");
}

describe("computeContentHash", () => {
  test("hashes primary bytes when available", () => {
    const bytes = new Uint8Array([0xff, 0x00, 0xab, 0xcd]);
    const got = computeContentHash({
      primaryBytes: bytes,
      storagePath: "ignored.jpg",
    });
    expect(got).toBe(sha256(bytes));
  });

  test("falls back to storage_path when bytes are null", () => {
    const got = computeContentHash({
      primaryBytes: null,
      storagePath: "drafts/abc123.jpg",
    });
    expect(got).toBe(sha256("drafts/abc123.jpg"));
  });

  test("empty bytes hash via sha256(empty) — matches Python semantics", () => {
    // Python's `primary_image_bytes is not None` check treats empty bytes
    // (b"") as a valid payload and hashes them. We mirror that here.
    const got = computeContentHash({
      primaryBytes: new Uint8Array(0),
      storagePath: "drafts/empty.jpg",
    });
    expect(got).toBe(sha256(new Uint8Array(0)));
    expect(got).not.toBe(sha256("drafts/empty.jpg"));
  });

  test("stable across calls", () => {
    const bytes = new Uint8Array([1, 2, 3, 4, 5]);
    const a = computeContentHash({ primaryBytes: bytes, storagePath: "x" });
    const b = computeContentHash({ primaryBytes: bytes, storagePath: "x" });
    expect(a).toBe(b);
  });
});

describe("sha256Hex", () => {
  test("matches node:crypto reference", () => {
    expect(sha256Hex("hello")).toBe(sha256("hello"));
    expect(sha256Hex(new Uint8Array([0, 1, 2]))).toBe(
      sha256(new Uint8Array([0, 1, 2])),
    );
  });
});
