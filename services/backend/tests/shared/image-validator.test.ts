/**
 * Port of `tests/shared/test_image_validator.py`.
 *
 * Goal: same happy/reject matrix as Python so a future contract-level
 * comparison (WP-15 or similar) can use either test suite as the golden.
 */

import { describe, expect, test } from "bun:test";
import sharp from "sharp";

import {
  ImageValidationError,
  MAX_IMAGE_SIZE,
  MIN_IMAGE_SIZE,
  sanitizeFilename,
  validateExtension,
  validateImageUpload,
  verifyImageContent,
} from "../../src/shared/image-validator";

async function buildPngBytes(size = 256): Promise<Uint8Array> {
  // Fill with cryptographically random bytes so the PNG encoder cannot
  // compress the payload down past the WP-01 raised image floor
  // (`MIN_IMAGE_BYTES = 20 KB`).
  const noise = await import("node:crypto").then(({ randomBytes }) =>
    randomBytes(size * size * 3),
  );
  const buf = await sharp(noise, {
    raw: { width: size, height: size, channels: 3 },
  })
    .png()
    .toBuffer();
  return new Uint8Array(buf);
}

describe("sanitizeFilename", () => {
  test("strips path components", () => {
    expect(sanitizeFilename("../uploads/photo.png")).toBe("photo.png");
  });

  test("rejects missing filename", () => {
    expect(() => sanitizeFilename("")).toThrow(/Missing filename/);
    expect(() => sanitizeFilename(null)).toThrow(/Missing filename/);
    expect(() => sanitizeFilename(undefined)).toThrow(/Missing filename/);
  });

  test("rejects single-dot / parent-dir sentinels", () => {
    expect(() => sanitizeFilename(".")).toThrow(/Invalid filename/);
    expect(() => sanitizeFilename("..")).toThrow(/Invalid filename/);
  });
});

describe("validateExtension", () => {
  test("normalizes case", () => {
    expect(validateExtension("PHOTO.JpG")).toBe(".jpg");
  });

  test("rejects unknown extension", () => {
    expect(() => validateExtension("file.txt")).toThrow(/not allowed/);
  });

  test("rejects missing extension", () => {
    expect(() => validateExtension("photo")).toThrow(/must have an extension/);
  });
});

describe("verifyImageContent", () => {
  test("rejects content smaller than MIN_IMAGE_SIZE", async () => {
    const payload = new Uint8Array(MIN_IMAGE_SIZE - 1).fill(120);
    expect(verifyImageContent(payload)).rejects.toThrow(/too small/);
  });

  test("rejects content larger than MAX_IMAGE_SIZE", async () => {
    const payload = new Uint8Array(MAX_IMAGE_SIZE + 1).fill(120);
    expect(verifyImageContent(payload)).rejects.toThrow(/too large/);
  });

  test("rejects non-image bytes", async () => {
    const payload = new Uint8Array(MIN_IMAGE_SIZE + 1).fill(120);
    expect(verifyImageContent(payload)).rejects.toThrow(/valid image/);
  });

  test("rejects an image at the old 100-byte floor (WP-01 raised floor regression)", async () => {
    // The 2026-04-24 ingest incident published events with 1.3 KB / 3.9 KB
    // grayscale stub JPEGs. With the raised floor in place, anything
    // below `MIN_IMAGE_SIZE` (20 KB) must be rejected at the validator —
    // the belt-and-braces guard for direct API calls that bypass the CLI.
    const payload = new Uint8Array(4 * 1024).fill(120);
    expect(verifyImageContent(payload)).rejects.toThrow(/too small/);
    expect(MIN_IMAGE_SIZE).toBeGreaterThanOrEqual(20 * 1024);
  });

  test("accepts a real PNG payload", async () => {
    const payload = await buildPngBytes();
    await verifyImageContent(payload);
  });
});

describe("validateImageUpload", () => {
  test("happy path returns canonical extension + payload", async () => {
    const content = await buildPngBytes();
    const result = await validateImageUpload("Photo.PNG", content);
    expect(result.ext).toBe(".png");
    expect(result.content).toBe(content);
  });

  test("raises when content fails magic-byte verification", async () => {
    const payload = new Uint8Array(200).fill(65);
    expect(validateImageUpload("photo.png", payload)).rejects.toBeInstanceOf(
      ImageValidationError,
    );
  });
});
