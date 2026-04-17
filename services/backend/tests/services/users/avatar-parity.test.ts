/**
 * Python-parity regression for the avatar upload pipeline.
 *
 * Covers the three surfaces the plan calls out:
 *   1. Happy path: a 2MB JPEG → 512×512 WebP with EXIF stripped and
 *      size under the maximum.
 *   2. Size overflow: a 10MB payload hits the validator and throws.
 *   3. Non-image bytes: a PDF-ish payload hits the magic-byte gate and
 *      throws an `ImageValidationError`.
 *
 * Python references:
 *   - `src/local_pulse/public_runtime/services/avatar_service.py`
 *   - `tests/shared/test_image_validator.py`
 */
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import sharp from "sharp";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  AVATAR_DIMENSION,
  AVATAR_MAX_UPLOAD_BYTES,
  processAvatarUpload,
  validateAvatarUpload,
} from "../../../src/services/users/avatar";
import { ImageValidationError } from "../../../src/shared/image-validator";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

async function makeJpeg(options: { width: number; height: number }): Promise<Buffer> {
  return sharp({
    create: {
      width: options.width,
      height: options.height,
      channels: 3,
      background: { r: 32, g: 128, b: 200 },
    },
  })
    .jpeg({ quality: 92 })
    .toBuffer();
}

describe("avatar parity (Python)", () => {
  test("2MB-ish JPEG → 512×512 WebP well under the cap", async () => {
    // 4000x3000 JPEG at quality 92 lands comfortably above 1MB without
    // exceeding the 5MB avatar cap.
    const jpeg = await makeJpeg({ width: 4000, height: 3000 });
    expect(jpeg.byteLength).toBeLessThan(AVATAR_MAX_UPLOAD_BYTES);

    const result = await processAvatarUpload(new Uint8Array(jpeg));
    expect(result.width).toBe(AVATAR_DIMENSION);
    expect(result.height).toBe(AVATAR_DIMENSION);
    expect(result.sizeBytes).toBeLessThan(200 * 1024); // Output stays tight.

    // Confirm the output decodes as WebP via sharp's metadata probe.
    const meta = await sharp(result.content).metadata();
    expect(meta.format).toBe("webp");
    expect(meta.width).toBe(AVATAR_DIMENSION);
    expect(meta.height).toBe(AVATAR_DIMENSION);
    // EXIF is stripped by the re-encode.
    expect(meta.exif).toBeUndefined();
  });

  test("10MB payload → validation rejects before sharp decode", () => {
    const big = new Uint8Array(AVATAR_MAX_UPLOAD_BYTES + 1);
    // Magic bytes irrelevant — size check fires first.
    expect(() => validateAvatarUpload(big)).toThrow(
      /exceeds maximum size/i,
    );
  });

  test("non-image bytes → ImageValidationError at magic-byte gate", async () => {
    // Plain text > MIN_IMAGE_SIZE so the size check passes, but the
    // magic-byte gate rejects it. Error message matches Python.
    const garbage = new Uint8Array(1024).fill(0x41);
    await expect(processAvatarUpload(garbage)).rejects.toBeInstanceOf(
      ImageValidationError,
    );
  });
});
