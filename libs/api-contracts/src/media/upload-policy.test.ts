/**
 * Regression coverage for the canonical extension → content-type map.
 *
 * Specifically pins the historical bug where the leading dot from
 * `path.extname()` leaked into `image/${ext}` and produced invalid MIMEs
 * like `image/.jpg`.
 */

import { describe, expect, it } from "bun:test";

import {
  canonicalContentType,
  EXTENSION_TO_CONTENT_TYPE,
  IMAGE_EXTENSIONS,
  IMAGE_MIME_TYPES,
  isImageExtension,
  isImageMimeType,
  isVideoExtension,
  isVideoMimeType,
  MEDIA_POLICY,
  VIDEO_EXTENSIONS,
  VIDEO_MIME_TYPES,
} from "../../src/media/upload-policy";

describe("canonicalContentType", () => {
  it("maps jpg → image/jpeg with or without leading dot", () => {
    expect(canonicalContentType(".jpg")).toBe("image/jpeg");
    expect(canonicalContentType("jpg")).toBe("image/jpeg");
  });

  it("maps jpeg → image/jpeg with or without leading dot", () => {
    expect(canonicalContentType(".jpeg")).toBe("image/jpeg");
    expect(canonicalContentType("jpeg")).toBe("image/jpeg");
  });

  it("maps png → image/png with or without leading dot", () => {
    expect(canonicalContentType(".png")).toBe("image/png");
    expect(canonicalContentType("png")).toBe("image/png");
  });

  it("maps webp → image/webp with or without leading dot", () => {
    expect(canonicalContentType(".webp")).toBe("image/webp");
    expect(canonicalContentType("webp")).toBe("image/webp");
  });

  it("maps gif → image/gif with or without leading dot", () => {
    expect(canonicalContentType(".gif")).toBe("image/gif");
    expect(canonicalContentType("gif")).toBe("image/gif");
  });

  it("maps mp4 → video/mp4 with or without leading dot", () => {
    expect(canonicalContentType(".mp4")).toBe("video/mp4");
    expect(canonicalContentType("mp4")).toBe("video/mp4");
  });

  it("maps mov → video/quicktime with or without leading dot", () => {
    expect(canonicalContentType(".mov")).toBe("video/quicktime");
    expect(canonicalContentType("mov")).toBe("video/quicktime");
  });

  it("maps webm → video/webm with or without leading dot", () => {
    expect(canonicalContentType(".webm")).toBe("video/webm");
    expect(canonicalContentType("webm")).toBe("video/webm");
  });

  it("maps m4v → video/x-m4v with or without leading dot", () => {
    expect(canonicalContentType(".m4v")).toBe("video/x-m4v");
    expect(canonicalContentType("m4v")).toBe("video/x-m4v");
  });

  it("accepts uppercase input", () => {
    expect(canonicalContentType(".JPG")).toBe("image/jpeg");
    expect(canonicalContentType("MP4")).toBe("video/mp4");
  });

  it("throws for unknown extensions", () => {
    expect(() => canonicalContentType(".txt")).toThrow(/Unknown media extension/);
    expect(() => canonicalContentType("")).toThrow(/Unknown media extension/);
  });

  it("never emits a value containing a literal leading dot (regression for image/.jpg bug)", () => {
    for (const ext of [...IMAGE_EXTENSIONS, ...VIDEO_EXTENSIONS]) {
      const mime = canonicalContentType(ext);
      // MIME must be of the form `kind/subtype` — no `kind/.subtype`.
      expect(mime).not.toMatch(/\/\./);
      expect(mime.split("/")[1]).toBeTruthy();
      expect(mime.split("/")[1]!.startsWith(".")).toBe(false);
    }
  });
});

describe("allowlists", () => {
  it("extension and MIME lists agree", () => {
    for (const ext of IMAGE_EXTENSIONS) {
      const mime = EXTENSION_TO_CONTENT_TYPE[ext]!;
      expect(IMAGE_MIME_TYPES.includes(mime as (typeof IMAGE_MIME_TYPES)[number]))
        .toBe(true);
    }
    for (const ext of VIDEO_EXTENSIONS) {
      const mime = EXTENSION_TO_CONTENT_TYPE[ext]!;
      expect(VIDEO_MIME_TYPES.includes(mime as (typeof VIDEO_MIME_TYPES)[number]))
        .toBe(true);
    }
  });

  it("isImageExtension / isVideoExtension accept dot-optional input", () => {
    expect(isImageExtension("jpg")).toBe(true);
    expect(isImageExtension(".JPG")).toBe(true);
    expect(isImageExtension(".mp4")).toBe(false);
    expect(isVideoExtension("mov")).toBe(true);
    expect(isVideoExtension(".MOV")).toBe(true);
    expect(isVideoExtension(".png")).toBe(false);
  });

  it("isImageMimeType / isVideoMimeType reject the other kind", () => {
    expect(isImageMimeType("image/jpeg")).toBe(true);
    expect(isImageMimeType("video/mp4")).toBe(false);
    expect(isVideoMimeType("video/quicktime")).toBe(true);
    expect(isVideoMimeType("image/png")).toBe(false);
  });
});

describe("MEDIA_POLICY bundle", () => {
  it("exposes sensible byte and count limits", () => {
    expect(MEDIA_POLICY.maxImageBytes).toBeGreaterThan(0);
    expect(MEDIA_POLICY.maxVideoBytes).toBeGreaterThan(
      MEDIA_POLICY.maxImageBytes,
    );
    expect(MEDIA_POLICY.maxPosterMediaFiles).toBeGreaterThanOrEqual(1);
    expect(MEDIA_POLICY.maxPosterVideoFiles).toBeGreaterThanOrEqual(0);
    expect(MEDIA_POLICY.maxPosterVideoFiles).toBeLessThanOrEqual(
      MEDIA_POLICY.maxPosterMediaFiles,
    );
  });

  it("enforces the WP-01 content-quality floors (image ≥ 20 KB, video ≥ 100 KB)", () => {
    // The 2026-04-24 incident posted 1.3 KB and 3.9 KB grayscale
    // placeholder JPEGs through the old 100-byte truncation floor. The
    // raised floor must clear those values.
    expect(MEDIA_POLICY.minImageBytes).toBeGreaterThanOrEqual(20 * 1024);
    expect(MEDIA_POLICY.minVideoBytes).toBeGreaterThanOrEqual(100 * 1024);
    expect(MEDIA_POLICY.minImageBytes).toBeGreaterThan(3.9 * 1024);
  });

  it("enforces the WP-01 minimum dimension floors (≥ 600 px short side)", () => {
    expect(MEDIA_POLICY.minImageDimension).toBeGreaterThanOrEqual(600);
    expect(MEDIA_POLICY.minVideoDimension).toBeGreaterThanOrEqual(600);
    // The 200×200 / 400×600 incident fixtures both fail at 600 px on
    // the short side.
    expect(MEDIA_POLICY.minImageDimension).toBeGreaterThan(400);
  });
});
