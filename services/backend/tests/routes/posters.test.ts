/**
 * Poster proxy route tests.
 *
 * Injects a fake `RangedSyncStorageClient` so the suite never hits R2.
 * Verifies cache headers, byte-range forwarding, and the rule that
 * draft-bucket key patterns always 404 (drafts are signed-URL-only).
 */

import { describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../src/app/createApp";
import { registerPosterRoutes } from "../../src/routes/posters";
import type { ObjectMetadata, ObjectPayload } from "../../src/storage/sync";
import type { RangedSyncStorageClient } from "../../src/storage/r2-sync";

function bodyOf(text: string): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(bytes);
      controller.close();
    },
  });
}

function fakeClient(overrides: Partial<RangedSyncStorageClient> = {}): RangedSyncStorageClient {
  return {
    async headObject(_key: string): Promise<ObjectMetadata | null> {
      return null;
    },
    async getObject(key: string): Promise<ObjectPayload | null> {
      return {
        key,
        contentType: "image/jpeg",
        contentLength: 9,
        etag: '"abc"',
        lastModified: new Date("2026-04-16T00:00:00Z"),
        body: bodyOf("JPEG-DATA"),
      };
    },
    async getObjectRange(
      key: string,
      _range: string,
    ): Promise<ObjectPayload | null> {
      return {
        key,
        contentType: "image/jpeg",
        contentLength: 4,
        etag: '"abc"',
        lastModified: new Date("2026-04-16T00:00:00Z"),
        body: bodyOf("JPEG"),
      };
    },
    ...overrides,
  };
}

function buildApp(client: RangedSyncStorageClient): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerPosterRoutes(app, { bucket: "posters", client });
  return app;
}

describe("registerPosterRoutes", () => {
  test("200 with cache headers + body", async () => {
    const app = buildApp(fakeClient());
    const res = await app.request("/api/posters/foo/bar.jpg");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toBe("image/jpeg");
    expect(res.headers.get("Cache-Control")).toBe(
      "public, max-age=31536000, immutable",
    );
    expect(res.headers.get("ETag")).toBe('"abc"');
    expect(res.headers.get("Accept-Ranges")).toBe("bytes");
    expect(await res.text()).toBe("JPEG-DATA");
  });

  test("range request → 206 + reduced body", async () => {
    const app = buildApp(fakeClient());
    const res = await app.request("/api/posters/foo/bar.jpg", {
      headers: { Range: "bytes=0-3" },
    });
    expect(res.status).toBe(206);
    expect(await res.text()).toBe("JPEG");
  });

  test("404 when object missing", async () => {
    const app = buildApp(
      fakeClient({
        async getObject() {
          return null;
        },
      }),
    );
    const res = await app.request("/api/posters/missing.jpg");
    expect(res.status).toBe(404);
  });

  test("drafts-bucket pattern is rejected with 404 before reaching storage", async () => {
    let called = false;
    const app = buildApp(
      fakeClient({
        async getObject(_key: string): Promise<ObjectPayload | null> {
          called = true;
          return null;
        },
      }),
    );
    const res = await app.request("/api/posters/drafts/user-1/foo.jpg");
    expect(res.status).toBe(404);
    expect(called).toBe(false);
  });

  test("path traversal returns 400", async () => {
    const app = buildApp(fakeClient());
    const res = await app.request("/api/posters/..%2Fsecret.txt");
    expect(res.status).toBe(400);
  });
});
