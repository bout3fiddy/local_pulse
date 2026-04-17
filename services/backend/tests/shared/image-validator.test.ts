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

async function buildPngBytes(size = 64): Promise<Uint8Array> {
  const buf = await sharp({
    create: {
      width: size,
      height: size,
      channels: 3,
      background: { r: 10, g: 20, b: 30 },
    },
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
