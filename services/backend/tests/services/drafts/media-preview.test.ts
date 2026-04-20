/**
 * media-preview — derivative helpers.
 *
 * Covers the new responsive-srcset pipeline: every width in
 * `DRAFT_DERIVATIVE_WIDTHS` must produce a valid WebP, corrupt input
 * must return an empty array (never throw), and the key derivation
 * helpers must match the frontend's `imageSources.ts` convention.
 */

import { describe, expect, test } from "bun:test";
import sharp from "sharp";

import {
  DRAFT_DERIVATIVE_WIDTHS,
  buildDraftImageDerivatives,
  derivativeKeyFor,
  derivativeKeysForStoragePath,
} from "../../../src/services/drafts/media-preview";

async function buildJpegBytes(width: number, height: number): Promise<Uint8Array> {
  const buf = await sharp({
    create: {
      width,
      height,
      channels: 3,
      background: { r: 10, g: 20, b: 30 },
    },
  })
    .jpeg({ quality: 80 })
    .toBuffer();
  return new Uint8Array(buf);
}

describe("derivativeKeyFor", () => {
  test("builds {parent}/derivatives/{width}/{stem}.webp", () => {
    expect(derivativeKeyFor("user-1", "abc", 480)).toBe(
      "user-1/derivatives/480/abc.webp",
    );
  });

  test("preserves nested parent paths", () => {
    expect(derivativeKeyFor("users/user-1", "xyz", 320)).toBe(
      "users/user-1/derivatives/320/xyz.webp",
    );
  });
});

describe("derivativeKeysForStoragePath", () => {
  test("emits the three widths derived from a flat storage path", () => {
    expect(derivativeKeysForStoragePath("u1/abc.jpg")).toEqual([
      "u1/derivatives/320/abc.webp",
      "u1/derivatives/480/abc.webp",
      "u1/derivatives/640/abc.webp",
    ]);
  });

  test("preserves nested parents and strips any extension", () => {
    expect(derivativeKeysForStoragePath("drafts/u@x.com/a.jpeg")).toEqual([
      "drafts/u@x.com/derivatives/320/a.webp",
      "drafts/u@x.com/derivatives/480/a.webp",
      "drafts/u@x.com/derivatives/640/a.webp",
    ]);
  });

  test("returns [] for paths without a parent segment", () => {
    expect(derivativeKeysForStoragePath("abc.jpg")).toEqual([]);
  });

  test("returns [] for a filename with no stem", () => {
    expect(derivativeKeysForStoragePath("u1/.jpg")).toEqual([]);
  });
});

describe("buildDraftImageDerivatives", () => {
  test("produces a valid WebP at each declared width", async () => {
    const bytes = await buildJpegBytes(1200, 800);
    const derivatives = await buildDraftImageDerivatives(bytes);

    expect(derivatives.map((d) => d.width)).toEqual([
      ...DRAFT_DERIVATIVE_WIDTHS,
    ]);

    for (const d of derivatives) {
      expect(d.contentType).toBe("image/webp");
      const meta = await sharp(Buffer.from(d.content)).metadata();
      expect(meta.format).toBe("webp");
      expect(meta.width).toBeDefined();
      // Width never exceeds the requested bound (fit: inside, no enlargement).
      expect(meta.width!).toBeLessThanOrEqual(d.width);
    }
  });

  test("never enlarges a source smaller than the target width", async () => {
    // 200x200 source must not stretch to 640.
    const bytes = await buildJpegBytes(200, 200);
    const derivatives = await buildDraftImageDerivatives(bytes);
    for (const d of derivatives) {
      const meta = await sharp(Buffer.from(d.content)).metadata();
      expect(meta.width!).toBeLessThanOrEqual(200);
    }
  });

  test("returns [] on corrupt bytes without throwing", async () => {
    const garbage = new Uint8Array([0x00, 0x01, 0x02, 0x03, 0x04]);
    const derivatives = await buildDraftImageDerivatives(garbage);
    expect(derivatives).toEqual([]);
  });
});
