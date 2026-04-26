/**
 * Draft media route integration — list, upload, sync, delete.
 *
 * The sql stub mirrors WP-04/09/10: routes the SQL statement text
 * through a handler table so each test can customize responses.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { Hono } from "hono";
import * as fs from "node:fs";
import * as path from "node:path";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { registerDraftMediaRoutes } from "../../../src/routes/drafts/media";
import type { AsyncStorageClient } from "../../../src/storage/async";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.AUTH_BYPASS = "true";
  process.env.AUTH_BYPASS_IN_TESTS = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.DRAFTS_BUCKET_NAME = "drafts";
  process.env.MAX_POSTER_MEDIA_FILES = "3";
  process.env.MAX_POSTER_VIDEO_FILES = "1";
  process.env.MAX_VIDEO_UPLOAD_BYTES = String(5 * 1024 * 1024);
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

interface Handler {
  match: (text: string) => boolean;
  handler: (params: readonly unknown[]) => Promise<unknown[]>;
}

function makeSqlStub(handlers: Handler[]) {
  const log: { text: string; params: readonly unknown[] }[] = [];

  async function exec(
    text: string,
    params: readonly unknown[],
  ): Promise<unknown[]> {
    log.push({ text, params });
    for (const h of handlers) {
      if (h.match(text)) return h.handler(params);
    }
    return [];
  }

  type Conn = {
    unsafe(text: string, params: readonly unknown[]): Promise<unknown[]>;
  };
  const conn: Conn = {
    async unsafe(text, params) {
      return exec(text, params);
    },
  };
  const sql = {
    async unsafe(text: string, params: readonly unknown[]) {
      return exec(text, params);
    },
    async begin(cb: (tx: Conn) => Promise<unknown>): Promise<unknown> {
      return cb(conn);
    },
  } as unknown as import("postgres").Sql;

  return { sql, log };
}

interface StorageSpy {
  readonly client: AsyncStorageClient;
  readonly puts: {
    bucket: string;
    key: string;
    size: number;
    contentType: string;
  }[];
  readonly deletes: { bucket: string; key: string }[];
}

function fakeStorage(): StorageSpy {
  const puts: {
    bucket: string;
    key: string;
    size: number;
    contentType: string;
  }[] = [];
  const deletes: { bucket: string; key: string }[] = [];
  const client: AsyncStorageClient = {
    async headObject() {
      return null;
    },
    async getObject() {
      return null;
    },
    async putObject(
      bucket: string,
      key: string,
      body: Uint8Array,
      contentType: string,
    ) {
      puts.push({ bucket, key, size: body.byteLength, contentType });
    },
    async copyObject() {
      return {
        key: "x",
        contentType: "application/octet-stream",
        contentLength: 0,
        etag: null,
        lastModified: null,
      };
    },
    async deleteObject(bucket: string, key: string) {
      deletes.push({ bucket, key });
    },
    async presignGet(_bucket: string, key: string, ttl: number) {
      return {
        url: `https://signed/${encodeURIComponent(key)}`,
        expiresAt: new Date(Date.now() + ttl * 1000),
      };
    },
  };
  return { client, puts, deletes };
}

function mountApp(deps: {
  sql: import("postgres").Sql;
  storage: AsyncStorageClient;
}): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerDraftMediaRoutes(app, {
    sql: deps.sql,
    storage: deps.storage,
    draftsBucket: "drafts",
  });
  return app;
}

// `MIN_IMAGE_BYTES` (WP-01) raised to 20 KB; `MIN_VIDEO_BYTES` raised to
// 200 KB. Test fixtures pad past those floors so the validator runs the
// magic-byte path on a representative payload.
const IMAGE_FIXTURE_PAD_BYTES = 24 * 1024;
const VIDEO_FIXTURE_PAD_BYTES = 256 * 1024;

function makePngBytes(): Uint8Array {
  // Base64 of a 1x1 transparent PNG, padded past the WP-01 floor so the
  // image validator clears its size check on the way to magic-byte
  // verification. PNG decoders stop at the IEND chunk, so the trailing
  // zero padding remains a valid PNG.
  const b64 =
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=";
  const decoded = Buffer.from(b64, "base64");
  const padding = new Uint8Array(Math.max(0, IMAGE_FIXTURE_PAD_BYTES - decoded.length));
  const out = new Uint8Array(decoded.length + padding.length);
  out.set(decoded, 0);
  out.set(padding, decoded.length);
  return out;
}

function makeMp4Bytes(): Uint8Array {
  // Minimal MP4 ftyp header + padding past the WP-01 video floor.
  const header = new Uint8Array([
    0x00, 0x00, 0x00, 0x20, // size
    0x66, 0x74, 0x79, 0x70, // 'ftyp'
    0x69, 0x73, 0x6f, 0x6d, // 'isom'
    0x00, 0x00, 0x02, 0x00,
    0x69, 0x73, 0x6f, 0x6d, // compat brand
    0x69, 0x73, 0x6f, 0x32,
    0x61, 0x76, 0x63, 0x31,
    0x6d, 0x70, 0x34, 0x31,
  ]);
  const padded = new Uint8Array(VIDEO_FIXTURE_PAD_BYTES);
  padded.set(header, 0);
  return padded;
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("GET /api/drafts/:draftId/media", () => {
  test("returns serialized media rows with signed URLs", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_draft_media m") &&
          t.includes("JOIN poster_drafts d"),
        handler: async () => [
          {
            id: "m-1",
            draft_id: "d-1",
            media_type: "image",
            storage_path: "u/a.jpg",
            preview_path: null,
            sort_order: 0,
            is_primary: true,
          },
        ],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Array<Record<string, unknown>>;
    expect(body).toHaveLength(1);
    expect(body[0]!.media_url).toContain("https://signed/");
    // Image fallback — preview reuses the media URL.
    expect(body[0]!.preview_url).toBe(body[0]!.media_url);
  });

  test("returns 404 when draft does not exist", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_draft_media m") && t.includes("JOIN poster_drafts d"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/22222222-2222-4222-8222-222222222222/media");
    expect(res.status).toBe(404);
  });
});

describe("POST /api/drafts/:draftId/media", () => {
  test("uploads a PNG, inserts a media row, returns signed URLs", async () => {
    let insertCalled = false;
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) =>
          t.includes("COUNT(*)") && t.includes("FROM poster_draft_media"),
        handler: async () => [{ total: 0, videos: 0 }],
      },
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("FOR UPDATE"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) => t.includes("INSERT INTO poster_draft_media"),
        handler: async (params) => {
          insertCalled = true;
          return [
            {
              id: "new-m-1",
              draft_id: params[0],
              media_type: params[1],
              storage_path: params[2],
              preview_path: params[3],
              sort_order: params[4],
              is_primary: params[5],
            },
          ];
        },
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const form = new FormData();
    const png = makePngBytes();
    form.append("file", new File([png], "poster.png", { type: "image/png" }));
    form.append("media_type", "image");
    form.append("sort_order", "0");
    form.append("is_primary", "true");

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media", {
      method: "POST",
      body: form,
    });
    expect(res.status).toBe(200);
    expect(insertCalled).toBe(true);

    const body = (await res.json()) as Record<string, unknown>;
    expect(body.id).toBe("new-m-1");
    expect(body.media_url).toContain("https://signed/");

    // We uploaded the original PNG, one `_preview.webp`, and three
    // responsive derivatives (320/480/640).
    const pngPuts = spy.puts.filter((p) => p.key.endsWith(".png"));
    const previewPuts = spy.puts.filter((p) => p.key.endsWith("_preview.webp"));
    const derivativePuts = spy.puts
      .filter((p) => p.key.includes("/derivatives/"))
      .map((p) => p.key)
      .sort();
    expect(pngPuts).toHaveLength(1);
    expect(previewPuts).toHaveLength(1);
    expect(derivativePuts).toHaveLength(3);
    expect(derivativePuts.every((k) => k.endsWith(".webp"))).toBe(true);
    expect(derivativePuts.some((k) => k.includes("/derivatives/320/"))).toBe(true);
    expect(derivativePuts.some((k) => k.includes("/derivatives/480/"))).toBe(true);
    expect(derivativePuts.some((k) => k.includes("/derivatives/640/"))).toBe(true);
  });

  test("accepts `upload` field (alias for `file`) and stores canonical MIME", async () => {
    // WP-02 regression: draft and edit upload endpoints must accept the
    // same multipart field shape. Historically drafts only accepted
    // `file`; edit accepted `file` or `upload`. The uploaded object's
    // Content-Type must also be a canonical MIME string — the pre-fix
    // code let a client-controlled `File.type` or fallback leak into
    // storage.
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) =>
          t.includes("COUNT(*)") && t.includes("FROM poster_draft_media"),
        handler: async () => [{ total: 0, videos: 0 }],
      },
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("FOR UPDATE"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) => t.includes("INSERT INTO poster_draft_media"),
        handler: async (params) => [
          {
            id: "new-m-upload",
            draft_id: params[0],
            media_type: params[1],
            storage_path: params[2],
            preview_path: params[3],
            sort_order: params[4],
            is_primary: params[5],
          },
        ],
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const form = new FormData();
    // Note: `upload` — not `file`. This was the edit-only shape pre-WP-02.
    form.append(
      "upload",
      new File([makePngBytes()], "poster.png", { type: "image/png" }),
    );
    form.append("media_type", "image");
    form.append("sort_order", "0");

    const res = await app.request(
      "/api/drafts/11111111-1111-4111-8111-111111111111/media",
      { method: "POST", body: form },
    );
    expect(res.status).toBe(200);

    // Original PNG upload carries a canonical Content-Type — no
    // `application/octet-stream` fallback, no `image/.png`.
    const pngPut = spy.puts.find((p) => p.key.endsWith(".png"));
    expect(pngPut).toBeDefined();
    expect(pngPut!.contentType).toBe("image/png");
    expect(pngPut!.contentType).not.toContain("/.");
  });

  test("returns 413 when media count would exceed cap", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) =>
          t.includes("COUNT(*)") && t.includes("FROM poster_draft_media"),
        handler: async () => [{ total: 3, videos: 0 }], // at cap
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const form = new FormData();
    form.append("file", new File([makePngBytes()], "p.png", { type: "image/png" }));
    form.append("media_type", "image");
    form.append("sort_order", "0");

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media", {
      method: "POST",
      body: form,
    });
    expect(res.status).toBe(413);
    // No upload should have fired.
    expect(spy.puts).toHaveLength(0);
  });

  test("uploads a valid MP4 video", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) =>
          t.includes("COUNT(*)") && t.includes("FROM poster_draft_media"),
        handler: async () => [{ total: 0, videos: 0 }],
      },
      {
        match: (t) =>
          t.includes("FROM poster_drafts") && t.includes("FOR UPDATE"),
        handler: async () => [{ ok: 1 }],
      },
      {
        match: (t) => t.includes("INSERT INTO poster_draft_media"),
        handler: async (params) => [
          {
            id: "new-m-2",
            draft_id: params[0],
            media_type: params[1],
            storage_path: params[2],
            preview_path: params[3],
            sort_order: params[4],
            is_primary: params[5],
          },
        ],
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const form = new FormData();
    form.append("file", new File([makeMp4Bytes()], "clip.mp4", { type: "video/mp4" }));
    form.append("media_type", "video");
    form.append("sort_order", "0");

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media", {
      method: "POST",
      body: form,
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.media_type).toBe("video");
    // Fake MP4 (ftyp header + zero-padded payload) has no decodable
    // frames → the poster-frame extractor returns null via the
    // best-effort branch and `preview_path` stays unset.
    expect(body.preview_path).toBeNull();
  });

  // Real-ffmpeg integration path. Uses the checked-in `tiny.mp4`
  // fixture (3s H.264/AAC clip at 320x240). Skip automatically when
  // ffmpeg is not on PATH so local runs without the binary still pass.
  const FIXTURE_PATH = path.join(
    import.meta.dir,
    "..",
    "..",
    "fixtures",
    "tiny.mp4",
  );
  const ffmpegAvailable = (() => {
    try {
      const which = Bun.spawnSync({
        cmd: ["which", "ffmpeg"],
        stdout: "pipe",
        stderr: "ignore",
      });
      return which.exitCode === 0 && fs.existsSync(FIXTURE_PATH);
    } catch {
      return false;
    }
  })();

  test.if(ffmpegAvailable)(
    "video upload produces a preview via real ffmpeg",
    async () => {
      const { sql } = makeSqlStub([
        {
          match: (t) =>
            t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
          handler: async () => [{ ok: 1 }],
        },
        {
          match: (t) =>
            t.includes("COUNT(*)") && t.includes("FROM poster_draft_media"),
          handler: async () => [{ total: 0, videos: 0 }],
        },
        {
          match: (t) =>
            t.includes("FROM poster_drafts") && t.includes("FOR UPDATE"),
          handler: async () => [{ ok: 1 }],
        },
        {
          match: (t) => t.includes("INSERT INTO poster_draft_media"),
          handler: async (params) => [
            {
              id: "new-m-real",
              draft_id: params[0],
              media_type: params[1],
              storage_path: params[2],
              preview_path: params[3],
              sort_order: params[4],
              is_primary: params[5],
            },
          ],
        },
      ]);
      const spy = fakeStorage();
      const app = mountApp({ sql, storage: spy.client });

      const bytes = fs.readFileSync(FIXTURE_PATH);
      const form = new FormData();
      form.append(
        "file",
        new File([bytes], "tiny.mp4", { type: "video/mp4" }),
      );
      form.append("media_type", "video");
      form.append("sort_order", "0");

      const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media", {
        method: "POST",
        body: form,
      });
      expect(res.status).toBe(200);
      const body = (await res.json()) as Record<string, unknown>;
      expect(body.media_type).toBe("video");
      // Preview URL is populated from the WebP poster frame.
      expect(body.preview_url).toContain("https://signed/");
      // The WebP preview landed in storage alongside the mp4.
      const webpPuts = spy.puts.filter((p) => p.key.endsWith(".webp"));
      expect(webpPuts.length).toBe(1);
      const mp4Puts = spy.puts.filter((p) => p.key.endsWith(".mp4"));
      expect(mp4Puts.length).toBe(1);
    },
  );
});

describe("PUT /api/drafts/:draftId/media", () => {
  test("rejects body with zero primary items when media is non-empty", async () => {
    const { sql } = makeSqlStub([]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        media: [
          { id: "m-1", sort_order: 0, is_primary: false },
          { id: "m-2", sort_order: 1, is_primary: false },
        ],
      }),
    });
    expect(res.status).toBe(400);
  });

  test("applies sort order + primary updates inside a transaction", async () => {
    let updates = 0;
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("SELECT m.id") && t.includes("FROM poster_draft_media m"),
        handler: async () => [{ id: "m-1" }, { id: "m-2" }],
      },
      {
        match: (t) =>
          t.includes("UPDATE poster_draft_media") &&
          t.includes("is_primary = FALSE"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("UPDATE poster_draft_media") &&
          t.includes("SET sort_order = $1"),
        handler: async () => {
          updates += 1;
          return [];
        },
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        media: [
          { id: "m-1", sort_order: 0, is_primary: true },
          { id: "m-2", sort_order: 1, is_primary: false },
        ],
      }),
    });
    expect(res.status).toBe(200);
    expect(updates).toBe(2);
  });
});

describe("DELETE /api/drafts/:draftId/media/:mediaId", () => {
  test("returns 404 when the row is missing", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("DELETE FROM poster_draft_media"),
        handler: async () => [],
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media/33333333-3333-4333-8333-333333333333", {
      method: "DELETE",
    });
    expect(res.status).toBe(404);
  });

  test("deletes DB row + storage object (video: no derivatives)", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("DELETE FROM poster_draft_media"),
        handler: async () => [
          {
            storage_path: "u/v.mp4",
            preview_path: "u/v_preview.webp",
            media_type: "video",
          },
        ],
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media/44444444-4444-4444-8444-444444444444", {
      method: "DELETE",
    });
    expect(res.status).toBe(200);
    const keys = spy.deletes.map((d) => d.key);
    expect(new Set(keys)).toEqual(new Set(["u/v.mp4", "u/v_preview.webp"]));
  });

  // Regression: the upload path ships three responsive WebP derivatives
  // at `{parent}/derivatives/{320,480,640}/{stem}.webp` alongside each
  // image. Before this fix, the DELETE handler only removed
  // `storage_path` and `preview_path`, orphaning the three derivative
  // objects in the drafts bucket on every image delete.
  test("image delete also removes derivative objects", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("DELETE FROM poster_draft_media"),
        handler: async () => [
          {
            storage_path: "u/a.jpg",
            preview_path: "u/a_preview.webp",
            media_type: "image",
          },
        ],
      },
    ]);
    const spy = fakeStorage();
    const app = mountApp({ sql, storage: spy.client });

    const res = await app.request("/api/drafts/11111111-1111-4111-8111-111111111111/media/55555555-5555-4555-8555-555555555555", {
      method: "DELETE",
    });
    expect(res.status).toBe(200);
    const keys = spy.deletes.map((d) => d.key);
    expect(new Set(keys)).toEqual(
      new Set([
        "u/a.jpg",
        "u/a_preview.webp",
        "u/derivatives/320/a.webp",
        "u/derivatives/480/a.webp",
        "u/derivatives/640/a.webp",
      ]),
    );
  });
});
