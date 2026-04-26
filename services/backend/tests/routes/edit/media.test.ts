/**
 * Edit-media route regression — WP-02.
 *
 * Specifically pins two things that regressed on `main`:
 *   1. The stored Content-Type on uploaded objects is a valid MIME string.
 *      The old `image/${ext}` / `video/${ext}` concatenation, combined
 *      with `validateExtension` returning `.jpg` (with the leading dot),
 *      produced values like `image/.jpg` and `video/.mp4` on every
 *      uploaded object.
 *   2. The edit upload accepts both `file` and `upload` multipart field
 *      names — matching what the drafts route now also accepts.
 *
 * The sql stub dispatches on statement text; we mock `db/pool` so the
 * shared `getPool()` resolves to the stub.
 */

import { afterEach, beforeEach, describe, expect, mock, test } from "bun:test";
import { Hono } from "hono";
import sharp from "sharp";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { resetBypassWarningForTesting } from "../../../src/auth/bypass";
import type { PosterStorage, UploadMediaObjectArgs, StoredMediaObject } from "../../../src/services/edit/poster-storage";

// Mock the pool module so the route's `getPool()` returns our stub.
const fakeSql = makeFakeSql();
mock.module("../../../src/db/pool", () => ({
  getPool: () => fakeSql,
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

// Dynamic import after mock installed.
const { registerMediaRoutes } = await import(
  "../../../src/routes/edit/media"
);

const POSTER_ID = "poster-1";
const OWNER_EMAIL = "owner@example.com";

function makeFakeSql() {
  async function unsafe(text: string, params: unknown[]): Promise<unknown[]> {
    // Poster ownership lookup (see services/edit/ownership.ts).
    if (text.includes("FROM posters p") && text.includes("WHERE poster_id = $1")) {
      const id = String(params[0]);
      if (id !== POSTER_ID) return [];
      return [
        {
          poster_id: POSTER_ID,
          uploaded_by: OWNER_EMAIL,
          status: "compiled",
          published: true,
          file_path: null,
          search_blob: null,
        },
      ];
    }
    // `advisoryLock`
    if (text.includes("pg_advisory_xact_lock")) return [];
    // `fetchPosterMediaCounts`
    if (text.includes("COUNT(*)") && text.includes("FROM poster_media")) {
      return [{ total: 0, videos: 0 }];
    }
    // `clearPrimaryMedia`
    if (text.includes("UPDATE poster_media") && text.includes("is_primary = FALSE")) {
      return [];
    }
    // `insertPosterMedia`
    if (text.includes("INSERT INTO poster_media")) {
      return [
        {
          id: "new-m-1",
          poster_id: params[0],
          media_type: params[1],
          storage_path: params[2],
          sort_order: params[3],
          is_primary: params[4],
          width: null,
          height: null,
          duration_seconds: null,
          preview_path: null,
        },
      ];
    }
    return [];
  }

  type Conn = { unsafe(text: string, params: unknown[]): Promise<unknown[]> };
  const conn: Conn = { unsafe };
  const sql = Object.assign(
    () => Promise.resolve([]),
    {
      unsafe,
      async begin(cb: (tx: Conn) => Promise<unknown>): Promise<unknown> {
        return cb(conn);
      },
    },
  );
  return sql as unknown as {
    unsafe: typeof unsafe;
    begin: (cb: (tx: Conn) => Promise<unknown>) => Promise<unknown>;
  };
}

interface StorageSpy extends PosterStorage {
  readonly puts: UploadMediaObjectArgs[];
}

function fakePosterStorage(): StorageSpy {
  const puts: UploadMediaObjectArgs[] = [];
  return {
    puts,
    async uploadObject(args: UploadMediaObjectArgs): Promise<StoredMediaObject> {
      puts.push(args);
      return {
        objectPath: `posters/${args.posterId}/fake`,
        contentType: args.contentType ?? "application/octet-stream",
      };
    },
    async deleteObject() {
      return true;
    },
  };
}

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

// `MIN_IMAGE_BYTES` (WP-01) = 20 KB. `MIN_VIDEO_BYTES` = 200 KB. Test
// fixtures are sized to clear those floors with headroom — production
// posters are well above. The PNG/JPEG builders fill 256×256 frames with
// high-frequency noise so the encoders produce ≥20 KB output.
const IMAGE_FIXTURE_PAD_BYTES = 24 * 1024;
const VIDEO_FIXTURE_PAD_BYTES = 256 * 1024;

async function buildPngBytes(): Promise<Uint8Array> {
  const dim = 256;
  const { randomBytes } = await import("node:crypto");
  const noise = randomBytes(dim * dim * 3);
  const buf = await sharp(noise, { raw: { width: dim, height: dim, channels: 3 } })
    .png()
    .toBuffer();
  return new Uint8Array(buf);
}

async function buildJpegBytes(): Promise<Uint8Array> {
  const dim = 256;
  const { randomBytes } = await import("node:crypto");
  const noise = randomBytes(dim * dim * 3);
  const buf = await sharp(noise, { raw: { width: dim, height: dim, channels: 3 } })
    .jpeg({ quality: 90 })
    .toBuffer();
  return new Uint8Array(buf);
}

/**
 * Minimal valid 1x1 lossy WebP ("VP8 " chunk). Decoded by `file-type`
 * as `image/webp`. Padded so it clears MIN_IMAGE_SIZE.
 */
function buildWebpBytes(): Uint8Array {
  // Base64-encoded 74-byte VP8-lossy WebP produced by `cwebp`.
  const b64 =
    "UklGRkoAAABXRUJQVlA4WAoAAAAQAAAAAAAAAAAAQUxQSAoAAAAAAAAAAAAAAAAAAABWUDggGgAAADABAJ0BKgEAAQADgDAlAAADAAD+/6qqAAAAAA==";
  const decoded = new Uint8Array(Buffer.from(b64, "base64"));
  const padded = new Uint8Array(Math.max(decoded.length, IMAGE_FIXTURE_PAD_BYTES));
  padded.set(decoded, 0);
  return padded;
}

/**
 * Minimal valid GIF89a image (1x1 pixel). Decoded by `file-type` as
 * `image/gif`. Padded so it clears MIN_IMAGE_SIZE — the trailing
 * `0x3b` is still present in the first bytes so the magic-byte
 * detector recognizes it.
 */
function buildGifBytes(): Uint8Array {
  // Canonical 42-byte "transparent 1x1 GIF".
  const hex =
    "47494638396101000100800000ffffffffffff21f904010a00010002024401003b";
  const decoded = new Uint8Array(
    hex.match(/.{2}/g)!.map((h) => parseInt(h, 16)),
  );
  const padded = new Uint8Array(Math.max(decoded.length, IMAGE_FIXTURE_PAD_BYTES));
  padded.set(decoded, 0);
  return padded;
}

function buildMp4Bytes(): Uint8Array {
  // Minimal MP4 ftyp header + padding for size.
  const header = new Uint8Array([
    0x00, 0x00, 0x00, 0x20,
    0x66, 0x74, 0x79, 0x70, // 'ftyp'
    0x69, 0x73, 0x6f, 0x6d, // 'isom'
    0x00, 0x00, 0x02, 0x00,
    0x69, 0x73, 0x6f, 0x6d,
    0x69, 0x73, 0x6f, 0x32,
    0x61, 0x76, 0x63, 0x31,
    0x6d, 0x70, 0x34, 0x31,
  ]);
  const padded = new Uint8Array(VIDEO_FIXTURE_PAD_BYTES);
  padded.set(header, 0);
  return padded;
}

function buildApp(storage: PosterStorage): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerMediaRoutes(app, { storage });
  return app;
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    AUTH_BYPASS: "true",
    AUTH_BYPASS_IN_TESTS: "true",
    AUTH_BYPASS_USER_EMAIL: OWNER_EMAIL,
    AUTH_BYPASS_USER_ID: "u-owner",
    OBSERVABILITY_PROVIDER: "noop",
    MAX_POSTER_MEDIA_FILES: "3",
    MAX_POSTER_VIDEO_FILES: "1",
    MAX_VIDEO_UPLOAD_BYTES: String(5 * 1024 * 1024),
  });
  resetBypassWarningForTesting();
});

afterEach(() => {
  setEnv({
    LOCAL_MODE: undefined,
    AUTH_BYPASS: undefined,
    AUTH_BYPASS_IN_TESTS: undefined,
    AUTH_BYPASS_USER_EMAIL: undefined,
    AUTH_BYPASS_USER_ID: undefined,
  });
  resetBypassWarningForTesting();
});

describe("POST /api/poster/:posterId/media — content-type formation", () => {
  const cases: Array<{
    label: string;
    filename: string;
    multipartMime: string;
    expectedContentType: string;
    bytes: () => Promise<Uint8Array> | Uint8Array;
    mediaType: "image" | "video";
  }> = [
    {
      label: "PNG filename → image/png",
      filename: "poster.png",
      multipartMime: "image/png",
      expectedContentType: "image/png",
      bytes: buildPngBytes,
      mediaType: "image",
    },
    {
      label: "JPG filename → image/jpeg (regression for image/.jpg bug)",
      filename: "poster.jpg",
      multipartMime: "image/jpeg",
      expectedContentType: "image/jpeg",
      bytes: buildJpegBytes,
      mediaType: "image",
    },
    {
      label: "JPEG filename → image/jpeg",
      filename: "poster.jpeg",
      multipartMime: "image/jpeg",
      expectedContentType: "image/jpeg",
      bytes: buildJpegBytes,
      mediaType: "image",
    },
    {
      label: "WEBP filename → image/webp",
      filename: "poster.webp",
      multipartMime: "image/webp",
      expectedContentType: "image/webp",
      bytes: () => buildWebpBytes(),
      mediaType: "image",
    },
    {
      label: "GIF filename → image/gif",
      filename: "poster.gif",
      multipartMime: "image/gif",
      expectedContentType: "image/gif",
      bytes: () => buildGifBytes(),
      mediaType: "image",
    },
    {
      label: "MP4 filename → video/mp4 (regression for video/.mp4 bug)",
      filename: "clip.mp4",
      multipartMime: "video/mp4",
      expectedContentType: "video/mp4",
      bytes: () => buildMp4Bytes(),
      mediaType: "video",
    },
  ];

  for (const c of cases) {
    test(c.label, async () => {
      const storage = fakePosterStorage();
      const app = buildApp(storage);

      const bytes = await c.bytes();
      const form = new FormData();
      form.append("file", new File([bytes], c.filename, { type: c.multipartMime }));
      form.append("media_type", c.mediaType);
      form.append("sort_order", "0");

      const res = await app.request(`/api/poster/${POSTER_ID}/media`, {
        method: "POST",
        body: form,
      });
      expect(res.status).toBe(200);
      expect(storage.puts).toHaveLength(1);
      const put = storage.puts[0]!;
      // Stored Content-Type MUST be a canonical MIME string. In
      // particular: no leading dot in the subtype — `image/.jpg` was
      // the bug we are pinning.
      expect(put.contentType).toBe(c.expectedContentType);
      expect(put.contentType).toMatch(/^[a-z]+\/[a-z0-9][a-z0-9+.\-]*$/);
      expect(put.contentType).not.toContain("/.");
    });
  }

  test("accepts `upload` multipart field (alias for `file`)", async () => {
    const storage = fakePosterStorage();
    const app = buildApp(storage);

    const bytes = await buildPngBytes();
    const form = new FormData();
    // Note: `upload` — not `file`. The route must still accept it.
    form.append("upload", new File([bytes], "poster.png", { type: "image/png" }));
    form.append("media_type", "image");
    form.append("sort_order", "0");

    const res = await app.request(`/api/poster/${POSTER_ID}/media`, {
      method: "POST",
      body: form,
    });
    expect(res.status).toBe(200);
    expect(storage.puts).toHaveLength(1);
    expect(storage.puts[0]!.contentType).toBe("image/png");
  });
});
