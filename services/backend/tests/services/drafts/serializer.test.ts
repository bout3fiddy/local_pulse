/**
 * Unit tests for `services/drafts/serializer.ts`. Covers:
 *   - Base row serializer (JSON parsing, timestamp coercion, urls normalization).
 *   - Primary-media signed-URL attachment (image → reuses mediaUrl for preview;
 *     video with no preview → null preview).
 *   - Single media-row serializer (signed URL pairing).
 */

import { describe, expect, test } from "bun:test";

import type { AsyncStorageClient } from "../../../src/storage/async";
import {
  serializeDraftBase,
  serializeDraftMediaRow,
  serializeDraftRowWithPrimaryMedia,
  type DraftMediaRowRaw,
  type DraftRowBase,
  type DraftRowWithPrimaryMedia,
} from "../../../src/services/drafts/serializer";

function fakeStorage(): AsyncStorageClient {
  return {
    async headObject() {
      return null;
    },
    async getObject() {
      return null;
    },
    async putObject() {
      // no-op
    },
    async copyObject() {
      return {
        key: "x",
        contentType: "image/jpeg",
        contentLength: 0,
        etag: null,
        lastModified: null,
      };
    },
    async deleteObject() {
      // no-op
    },
    async presignGet(bucket, key, ttl) {
      return {
        url: `https://signed/${bucket}/${encodeURIComponent(key)}`,
        expiresAt: new Date(Date.now() + ttl * 1000),
      };
    },
  };
}

const BASE_ROW: DraftRowBase = {
  id: "00000000-0000-0000-0000-000000000001",
  user_email: "u@x.com",
  urls: JSON.stringify(["https://a.example", "https://b.example"]),
  ticket_url: "https://tix.example",
  location_hint: "Amsterdam",
  extra_context: null,
  status: "ready",
  error_message: null,
  metadata: JSON.stringify({ event_title: "T", poster_id: "p-1" }),
  event_data: null,
  created_at: new Date("2026-04-16T10:00:00Z"),
  updated_at: new Date("2026-04-16T10:05:00Z"),
};

describe("serializeDraftBase", () => {
  test("parses JSON-as-string fields and coerces timestamps", () => {
    const out = serializeDraftBase(BASE_ROW);
    expect(out.id).toBe("00000000-0000-0000-0000-000000000001");
    expect(out.urls).toEqual(["https://a.example", "https://b.example"]);
    expect(out.metadata).toEqual({ event_title: "T", poster_id: "p-1" });
    expect(out.created_at).toBe("2026-04-16T10:00:00.000Z");
    expect(out.updated_at).toBe("2026-04-16T10:05:00.000Z");
  });

  test("drops empty / non-string entries from urls", () => {
    const row: DraftRowBase = { ...BASE_ROW, urls: ["x", "", "  ", 42, null] };
    const out = serializeDraftBase(row);
    expect(out.urls).toEqual(["x"]);
  });

  test("unexpected metadata type becomes null", () => {
    const row: DraftRowBase = { ...BASE_ROW, metadata: JSON.stringify([1, 2]) };
    const out = serializeDraftBase(row);
    expect(out.metadata).toBeNull();
  });

  test("malformed JSON string in urls is coerced to a single-element array", () => {
    const row: DraftRowBase = { ...BASE_ROW, urls: "not-json" };
    const out = serializeDraftBase(row);
    expect(out.urls).toEqual(["not-json"]);
  });
});

describe("serializeDraftRowWithPrimaryMedia", () => {
  const deps = { storage: fakeStorage(), bucket: "drafts" };

  test("image row reuses full-res URL as preview when preview_path is absent", async () => {
    const row: DraftRowWithPrimaryMedia = {
      ...BASE_ROW,
      primary_media_storage_path: "user-1/abc.jpg",
      primary_media_preview_path: null,
      primary_media_type: "image",
    };
    const out = await serializeDraftRowWithPrimaryMedia(deps, row);
    expect(out.primary_media_url).toContain("https://signed/drafts/");
    expect(out.primary_media_preview_url).toBe(out.primary_media_url);
  });

  test("video row without preview has null preview_url (never the MP4)", async () => {
    const row: DraftRowWithPrimaryMedia = {
      ...BASE_ROW,
      primary_media_storage_path: "user-1/clip.mp4",
      primary_media_preview_path: null,
      primary_media_type: "video",
    };
    const out = await serializeDraftRowWithPrimaryMedia(deps, row);
    expect(out.primary_media_url).toContain("https://signed/drafts/");
    expect(out.primary_media_preview_url).toBeNull();
  });

  test("explicit preview_path wins over the fallback", async () => {
    const row: DraftRowWithPrimaryMedia = {
      ...BASE_ROW,
      primary_media_storage_path: "user-1/clip.mp4",
      primary_media_preview_path: "user-1/clip_preview.webp",
      primary_media_type: "video",
    };
    const out = await serializeDraftRowWithPrimaryMedia(deps, row);
    expect(out.primary_media_preview_url).toContain("clip_preview.webp");
    expect(out.primary_media_preview_url).not.toBe(out.primary_media_url);
  });

  test("no primary media → both URL fields are null", async () => {
    const row: DraftRowWithPrimaryMedia = {
      ...BASE_ROW,
      primary_media_storage_path: null,
      primary_media_preview_path: null,
      primary_media_type: null,
    };
    const out = await serializeDraftRowWithPrimaryMedia(deps, row);
    expect(out.primary_media_url).toBeNull();
    expect(out.primary_media_preview_url).toBeNull();
  });
});

describe("serializeDraftMediaRow", () => {
  test("produces signed URLs for both storage + preview paths", async () => {
    const deps = { storage: fakeStorage(), bucket: "drafts" };
    const row: DraftMediaRowRaw = {
      id: "m-1",
      draft_id: "d-1",
      media_type: "image",
      storage_path: "user-1/abc.jpg",
      preview_path: "user-1/abc_preview.webp",
      sort_order: 0,
      is_primary: true,
    };
    const out = await serializeDraftMediaRow(deps, row);
    expect(out.id).toBe("m-1");
    expect(out.media_type).toBe("image");
    expect(out.media_url).toContain("abc.jpg");
    expect(out.preview_url).toContain("abc_preview.webp");
    expect(out.is_primary).toBe(true);
  });
});
