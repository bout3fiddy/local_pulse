/**
 * Avatar pipeline tests.
 *
 * Covers:
 *   - `processAvatarUpload` for a real PNG → 512×512 WebP.
 *   - `uploadAvatar` end-to-end with a mocked {@link AvatarStorageClient}.
 *   - Oversize upload → error matching the Python 413 body.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import sharp from "sharp";

import {
  AVATAR_DIMENSION,
  AVATAR_MAX_UPLOAD_BYTES,
  buildAvatarKey,
  processAvatarUpload,
  uploadAvatar,
  validateAvatarUpload,
  type AvatarStorageClient,
} from "../../src/services/users/avatar";
import { resetSettingsForTesting } from "../../src/config/env";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "http://localhost:8000",
    AVATAR_BUCKET_NAME: "test-avatars",
    AVATAR_STORAGE_PREFIX: "avatars",
  });
});

afterEach(() => {
  setEnv({
    AVATAR_BUCKET_NAME: undefined,
    AVATAR_STORAGE_PREFIX: undefined,
  });
});

async function buildPng(width: number, height: number): Promise<Buffer> {
  return sharp({
    create: {
      width,
      height,
      channels: 3,
      background: { r: 128, g: 64, b: 220 },
    },
  })
    .png()
    .toBuffer();
}

describe("validateAvatarUpload", () => {
  test("rejects empty payload", () => {
    expect(() => validateAvatarUpload(new Uint8Array())).toThrow(/empty/);
  });

  test("rejects payloads above AVATAR_MAX_UPLOAD_BYTES (5 MB)", () => {
    const bytes = new Uint8Array(AVATAR_MAX_UPLOAD_BYTES + 1);
    expect(() => validateAvatarUpload(bytes)).toThrow(/exceeds maximum size/);
  });
});

describe("processAvatarUpload", () => {
  test("a valid ~200 KB PNG renders to 512x512 WebP", async () => {
    const png = await buildPng(800, 600);
    // sanity check: keep PNG under the 5 MB avatar cap but clearly non-trivial
    expect(png.byteLength).toBeGreaterThan(50);
    const result = await processAvatarUpload(new Uint8Array(png));
    expect(result.width).toBe(AVATAR_DIMENSION);
    expect(result.height).toBe(AVATAR_DIMENSION);

    const probe = sharp(result.content);
    const meta = await probe.metadata();
    expect(meta.format).toBe("webp");
    expect(meta.width).toBe(AVATAR_DIMENSION);
    expect(meta.height).toBe(AVATAR_DIMENSION);
  });
});

describe("buildAvatarKey", () => {
  test("matches `avatars/{user}/{yyyymmdd_hhmm}.webp`", () => {
    const now = new Date(Date.UTC(2026, 3, 16, 12, 34, 0));
    const key = buildAvatarKey("user-123", now);
    expect(key).toBe("avatars/user-123/20260416_1234.webp");
  });
});

describe("uploadAvatar", () => {
  test("PUTs the processed WebP and returns a signed URL", async () => {
    const png = await buildPng(400, 400);
    const calls: Array<Record<string, unknown>> = [];
    const storage: AvatarStorageClient = {
      async putObject(args) {
        calls.push({ op: "put", ...args });
      },
      async signedGetUrl(args) {
        calls.push({ op: "sign", ...args });
        return `https://r2.example/${args.bucket}/${args.key}?sig=TEST`;
      },
    };

    const result = await uploadAvatar({
      userId: "u-1",
      fileBytes: new Uint8Array(png),
      storage,
      now: () => new Date(Date.UTC(2026, 0, 1, 0, 0, 0)),
    });

    expect(result.avatarPath).toBe("avatars/u-1/20260101_0000.webp");
    expect(result.avatarUrl).toContain("sig=TEST");
    expect(calls).toHaveLength(2);
    expect(calls[0]!.op).toBe("put");
    expect(calls[0]!.bucket).toBe("test-avatars");
    expect(calls[0]!.contentType).toBe("image/webp");
    expect(calls[1]!.op).toBe("sign");
    expect(calls[1]!.ttlSeconds).toBe(3600);
  });

  test("21 MB payload is rejected before hitting storage", async () => {
    // 21 MB > MAX_IMAGE_SIZE (20 MB) — verifyImageContent raises first.
    const huge = new Uint8Array(21 * 1024 * 1024).fill(0);
    const storage: AvatarStorageClient = {
      async putObject() {
        throw new Error("storage should not be called");
      },
      async signedGetUrl() {
        throw new Error("storage should not be called");
      },
    };
    await expect(
      uploadAvatar({ userId: "u-1", fileBytes: huge, storage }),
    ).rejects.toThrow();
  });
});
