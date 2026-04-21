/**
 * Narrow regression scenarios for the publish pipeline.
 *
 * The broad orchestration is covered by `publish.integration.test.ts`.
 * This file pins two behaviors:
 *   1. Entities insert preserves the caller-supplied order via the
 *      UNNEST sort_order column.
 *   2. The UPDATE ... search_blob statement carries title + venue +
 *      entity names so search ranks consistently.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import { publishDraft } from "../../../src/services/publish";
import type { PublishDeps } from "../../../src/services/publish";
import type { AsyncStorageClient } from "../../../src/storage/async";
import type { ObjectMetadata, ObjectPayload } from "../../../src/storage/sync";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.AUTH_BYPASS = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.R2_BUCKET_NAME = "posters";
  process.env.DRAFTS_BUCKET_NAME = "drafts";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

function fakeStorage(): AsyncStorageClient {
  return {
    async headObject(): Promise<ObjectMetadata | null> {
      return null;
    },
    async getObject(_bucket, key): Promise<ObjectPayload | null> {
      const body = new ReadableStream<Uint8Array>({
        start(c) {
          c.enqueue(new TextEncoder().encode("FAKE-JPEG-BYTES"));
          c.close();
        },
      });
      return {
        key,
        contentType: "image/jpeg",
        contentLength: 15,
        etag: null,
        lastModified: null,
        body,
      };
    },
    async putObject() {
      return;
    },
    async copyObject(_src, _srcKey, _dst, dstKey): Promise<ObjectMetadata> {
      return {
        key: dstKey,
        contentType: "image/jpeg",
        contentLength: 0,
        etag: null,
        lastModified: null,
      };
    },
    async deleteObject() {
      return;
    },
    async presignGet(_bucket, _key, ttl) {
      return { url: "https://signed", expiresAt: new Date(Date.now() + ttl * 1000) };
    },
  };
}

interface Statement {
  text: string;
  params: readonly unknown[];
}

function makeSqlStub(options: {
  eventData: Record<string, unknown>;
  posterId?: string;
}): { sql: PublishDeps["sql"]; log: Statement[] } {
  const log: Statement[] = [];
  const posterId = options.posterId ?? "poster-42";

  async function execOn(text: string, params: readonly unknown[]) {
    log.push({ text, params });
    if (text.includes("FROM poster_drafts") && text.includes("FOR UPDATE")) {
      return [{ id: "draft-1", user_email: "u@x.com", event_data: options.eventData }];
    }
    if (text.includes("FROM poster_drafts")) {
      // Pre-lock snapshot read for venue-resolver.
      return [{ event_data: options.eventData }];
    }
    if (text.includes("FROM poster_draft_media")) {
      return [
        {
          id: 1,
          draft_id: "draft-1",
          media_type: "image",
          storage_path: "drafts/u@x.com/a.jpg",
          preview_path: null,
          sort_order: 0,
          is_primary: true,
          width: null,
          height: null,
          duration_seconds: null,
        },
      ];
    }
    if (text.includes("FROM events e") && text.includes("JOIN posters p")) return [];
    if (text.includes("INSERT INTO posters")) return [{ poster_id: posterId }];
    return [];
  }

  type Conn = { unsafe(t: string, p: readonly unknown[]): Promise<unknown[]> };
  const conn: Conn = {
    async unsafe(text, params) {
      return execOn(text, params);
    },
  };
  const sql = {
    // `readDraftVenueSnapshot` runs pre-transaction; same handler.
    async unsafe(text: string, params: readonly unknown[]) {
      return execOn(text, params);
    },
    async begin(cb: (tx: Conn) => Promise<unknown>) {
      return cb(conn);
    },
  } as unknown as PublishDeps["sql"];
  return { sql, log };
}

const BASE_EVENT_DATA = {
  title: "My Test Event",
  event_datetime_ranges: [{ start: "2026-04-20T18:00:00+02:00", stop: null }],
  venue_name: "The Venue",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["techno"],
  description: null,
  description_paragraphs: [],
  performers: [],
  lineup_text: null,
  pricing: null,
  embed_urls: [],
  ticketing_url: null,
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
};

const DEFAULT_OPTIONS = {
  draftsBucket: "drafts",
  postersBucket: "posters",
  dedupe: {
    strongMatchThreshold: 0.82,
    maxCandidates: 25,
    dateWindowHours: 48,
  },
};

describe("publish parity / entity ordering", () => {
  test("insertEntities preserves caller order via UNNEST sort_order", async () => {
    const entities = [
      { name: "Alpha", entity_type: "performer" },
      { name: "Bravo", entity_type: "host" },
      { name: "Charlie", entity_type: "guest" },
    ];
    const { sql, log } = makeSqlStub({
      eventData: { ...BASE_EVENT_DATA, entities },
    });

    await publishDraft(
      { sql, storage: fakeStorage(), options: DEFAULT_OPTIONS },
      { draftId: "draft-1", userEmail: "u@x.com" },
    );

    const entityInsert = log.find((s) =>
      s.text.includes("INSERT INTO entities") && s.text.includes("UNNEST"),
    );
    expect(entityInsert).toBeDefined();
    const params = entityInsert!.params as readonly unknown[];
    // UNNEST parameter layout: [posterId, names[], types[], descs[], roles[], links[], sortOrders[]].
    const names = params[1] as string[];
    const types = params[2] as string[];
    const sortOrders = params[6] as number[];
    expect(names).toEqual(["Alpha", "Bravo", "Charlie"]);
    expect(types).toEqual(["performer", "host", "guest"]);
    expect(sortOrders).toEqual([0, 1, 2]);
  });
});

describe("publish parity / search_blob composition", () => {
  test("UPDATE posters SET search_blob captures title + venue + entity names", async () => {
    const entities = [
      { name: "Kraftwerk", entity_type: "performer" },
      { name: "Boiler Room", entity_type: "host" },
    ];
    const { sql, log } = makeSqlStub({
      eventData: { ...BASE_EVENT_DATA, entities },
    });

    await publishDraft(
      { sql, storage: fakeStorage(), options: DEFAULT_OPTIONS },
      { draftId: "draft-1", userEmail: "u@x.com" },
    );

    const blobUpdate = log.find(
      (s) => s.text.includes("UPDATE posters") && s.text.includes("search_blob"),
    );
    expect(blobUpdate).toBeDefined();
    // The search_blob payload is passed as one of the params — we look
    // for either a stringified JSON or a JS object.
    const params = blobUpdate!.params as readonly unknown[];
    const serialized = params
      .map((p) => (typeof p === "string" ? p : JSON.stringify(p)))
      .join(" ");
    // Title, venue name/city, and entity names should all appear.
    expect(serialized).toContain("My Test Event");
    expect(serialized).toContain("The Venue");
    expect(serialized).toContain("Amsterdam");
    expect(serialized).toContain("Kraftwerk");
    expect(serialized).toContain("Boiler Room");
  });
});
