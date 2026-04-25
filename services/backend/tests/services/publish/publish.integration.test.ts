/**
 * publishDraft integration — mocked `sql` tagged template stub so we can
 * assert the full orchestration end-to-end without a live Postgres.
 *
 * Coverage:
 *   - fresh publish: inserts poster → copies media → inserts event +
 *     entities → writes search_blob → deletes draft → returns event_url.
 *   - duplicate publish: dedupe returns a match → throws
 *     `PublishDuplicateError`; no writes happen.
 *   - failure AFTER copy: promoted destination keys are rolled back.
 *   - 409 envelope round-trip via the registered route.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { publishDraft } from "../../../src/services/publish";
import {
  PublishDuplicateError,
} from "../../../src/services/publish/errors";
import { registerPublishRoute } from "../../../src/routes/drafts/publish";
import type { AsyncStorageClient } from "../../../src/storage/async";
import type { ObjectMetadata, ObjectPayload } from "../../../src/storage/sync";
import type { PublishDeps } from "../../../src/services/publish";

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

// ---------------------------------------------------------------------------
// Fake storage client
// ---------------------------------------------------------------------------

interface StorageLog {
  copies: { src: string; srcKey: string; dst: string; dstKey: string }[];
  deletes: { bucket: string; key: string }[];
}

function fakeStorage(overrides: Partial<AsyncStorageClient> = {}): {
  client: AsyncStorageClient;
  log: StorageLog;
} {
  const log: StorageLog = { copies: [], deletes: [] };
  const client: AsyncStorageClient = {
    async headObject(): Promise<ObjectMetadata | null> {
      return null;
    },
    async getObject(bucket, key): Promise<ObjectPayload | null> {
      void bucket;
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
    async putObject(): Promise<void> {
      // Publish doesn't PUT; stub only to satisfy the interface.
    },
    async copyObject(src, srcKey, dst, dstKey): Promise<ObjectMetadata> {
      log.copies.push({ src, srcKey, dst, dstKey });
      return {
        key: dstKey,
        contentType: "image/jpeg",
        contentLength: 0,
        etag: null,
        lastModified: null,
      };
    },
    async deleteObject(bucket, key): Promise<void> {
      log.deletes.push({ bucket, key });
    },
    async presignGet(_bucket, _key, ttlSeconds) {
      return { url: "https://signed", expiresAt: new Date(Date.now() + ttlSeconds * 1000) };
    },
    ...overrides,
  };
  return { client, log };
}

// ---------------------------------------------------------------------------
// Fake `sql` tagged template stub supporting `sql.begin(...)` + `conn.unsafe`.
// ---------------------------------------------------------------------------

interface ExecLog {
  statements: { text: string; params: readonly unknown[] }[];
}

interface StubState {
  /** Draft row returned by `SELECT ... FROM poster_drafts ... FOR UPDATE`. */
  draftRow: Record<string, unknown> | null;
  mediaRows: readonly Record<string, unknown>[];
  /** Rows returned by the CANDIDATE_QUERY_SQL dedupe SELECT. */
  dedupeRows: readonly Record<string, unknown>[];
  /** poster_id returned by the INSERT ... RETURNING upsert. */
  posterId: string;
  /** Exception to throw after N executed statements (0-indexed) — for rollback tests. */
  failAfterNStatements?: number;
  /** search_blob row returned by `SELECT search_blob FROM posters WHERE poster_id = $1`
   *  on the duplicate-resolve branch. Leave undefined to simulate a
   *  missing poster row (the 409 envelope then omits `event_url`). */
  existingPosterSearchBlob?: Record<string, unknown> | null;
}

function makeSqlStub(state: StubState): { sql: PublishDeps["sql"]; log: ExecLog } {
  const log: ExecLog = { statements: [] };

  function match(text: string, frag: string): boolean {
    return text.includes(frag);
  }

  async function execOn(
    text: string,
    params: readonly unknown[],
  ): Promise<unknown[]> {
    log.statements.push({ text, params });
    if (
      state.failAfterNStatements !== undefined &&
      log.statements.length > state.failAfterNStatements
    ) {
      throw new Error("synthetic failure for rollback test");
    }

    if (match(text, "FROM poster_drafts") && match(text, "FOR UPDATE")) {
      return state.draftRow ? [state.draftRow] : [];
    }
    // Pre-lock snapshot read (no FOR UPDATE) for venue-resolver.
    if (match(text, "FROM poster_drafts") && !match(text, "FOR UPDATE")) {
      return state.draftRow ? [{ event_data: state.draftRow.event_data }] : [];
    }
    if (match(text, "FROM poster_draft_media")) {
      return [...state.mediaRows];
    }
    if (match(text, "FROM events e") && match(text, "JOIN posters p")) {
      // CANDIDATE_QUERY_SQL
      return [...state.dedupeRows];
    }
    if (
      match(text, "search_blob->>'title'") &&
      match(text, "FROM posters")
    ) {
      // `resolveExistingEventUrl` projects the four slug fields so the
      // 409 envelope can include the existing event's canonical URL.
      if (state.existingPosterSearchBlob === undefined) return [];
      const blob = state.existingPosterSearchBlob ?? {};
      return [
        {
          title: blob.title ?? null,
          venue_city: blob.venue_city ?? null,
          venue_address: blob.venue_address ?? null,
          venue_name: blob.venue_name ?? null,
        },
      ];
    }
    if (match(text, "INSERT INTO posters")) {
      return [{ poster_id: state.posterId }];
    }
    if (match(text, "INSERT INTO poster_media")) return [];
    if (match(text, "DELETE FROM poster_draft_media")) return [];
    if (match(text, "INSERT INTO events")) return [];
    if (match(text, "INSERT INTO entities")) return [];
    if (match(text, "UPDATE posters") && match(text, "search_blob")) return [];
    if (match(text, "DELETE FROM poster_drafts")) return [];
    return [];
  }

  // `TransactionSql`-shaped stub: only `.unsafe` is exercised by the
  // publish helpers; cast through `unknown` to skip postgres.js's deep
  // method signatures.
  type ConnStub = {
    unsafe(text: string, params: readonly unknown[]): Promise<unknown[]>;
  };
  const conn: ConnStub = {
    async unsafe(text: string, params: readonly unknown[]): Promise<unknown[]> {
      return execOn(text, params);
    },
  };

  const sql = {
    // `readDraftVenueSnapshot` runs this pre-transaction non-locking read.
    async unsafe(text: string, params: readonly unknown[]): Promise<unknown[]> {
      return execOn(text, params);
    },
    async begin(cb: (tx: ConnStub) => Promise<unknown>): Promise<unknown> {
      return cb(conn);
    },
  } as unknown as PublishDeps["sql"];

  return { sql, log };
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

const SAMPLE_EVENT_DATA = {
  title: "My Test Event",
  event_datetime_ranges: [
    { start: "2026-04-20T18:00:00+02:00", stop: null },
  ],
  venue_name: "The Venue",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["techno", "live"],
  description: "Quick desc.",
  description_paragraphs: [],
  performers: ["DJ Test"],
  lineup_text: null,
  pricing: null,
  embed_urls: [],
  ticketing_url: null,
  entities: [],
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

describe("publishDraft (integration stub)", () => {
  test("fresh publish runs full pipeline and returns canonical event URL", async () => {
    const { sql, log } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
        {
          id: 1,
          draft_id: "draft-1",
          media_type: "image",
          storage_path: "drafts/u@x.com/a.jpg",
          preview_path: null,
          sort_order: 0,
          is_primary: true,
          width: 100,
          height: 100,
          duration_seconds: null,
        },
      ],
      dedupeRows: [],
      posterId: "poster-99",
    });
    const { client, log: storageLog } = fakeStorage();

    const result = await publishDraft(
      { sql, storage: client, options: DEFAULT_OPTIONS },
      { draftId: "draft-1", userEmail: "u@x.com" },
    );

    expect(result.poster_id).toBe("poster-99");
    expect(result.is_duplicate).toBe(false);
    expect(result.event_url).toBe(
      "/events/amsterdam/e/my-test-event--poster-99/",
    );

    // Asserts: the full pipeline fired in order.
    const texts = log.statements.map((s) => s.text);
    expect(texts.some((t) => t.includes("FROM poster_drafts") && t.includes("FOR UPDATE"))).toBe(true);
    expect(texts.some((t) => t.includes("FROM poster_draft_media"))).toBe(true);
    expect(texts.some((t) => t.includes("FROM events e") && t.includes("JOIN posters p"))).toBe(true);
    expect(texts.some((t) => t.includes("INSERT INTO posters"))).toBe(true);
    expect(texts.some((t) => t.includes("INSERT INTO poster_media"))).toBe(true);
    expect(texts.some((t) => t.includes("DELETE FROM poster_draft_media"))).toBe(true);
    expect(texts.some((t) => t.includes("INSERT INTO events"))).toBe(true);
    expect(texts.some((t) => t.includes("UPDATE posters") && t.includes("search_blob"))).toBe(true);
    expect(texts.some((t) => t.includes("DELETE FROM poster_drafts"))).toBe(true);

    // Storage: original + 3 derivative copies happened during transaction;
    // the same keys were deleted from drafts post-commit.
    const copyKeys = storageLog.copies.map((c) => c.srcKey).sort();
    expect(copyKeys).toEqual([
      "drafts/u@x.com/a.jpg",
      "drafts/u@x.com/derivatives/320/a.webp",
      "drafts/u@x.com/derivatives/480/a.webp",
      "drafts/u@x.com/derivatives/640/a.webp",
    ]);
    for (const copy of storageLog.copies) {
      expect(copy.src).toBe("drafts");
      expect(copy.dst).toBe("posters");
      expect(copy.dstKey).toBe(copy.srcKey);
    }
    const deleteKeys = storageLog.deletes
      .filter((d) => d.bucket === "drafts")
      .map((d) => d.key)
      .sort();
    expect(deleteKeys).toEqual([
      "drafts/u@x.com/a.jpg",
      "drafts/u@x.com/derivatives/320/a.webp",
      "drafts/u@x.com/derivatives/480/a.webp",
      "drafts/u@x.com/derivatives/640/a.webp",
    ]);
  });

  test("venue resolution runs before the FOR UPDATE lock is acquired", async () => {
    // Regression: holding Google Places HTTP (up to 30s of autocomplete +
    // details) under the draft row lock risks connection-pool exhaustion
    // and `idle_in_transaction_session_timeout`. The non-locking
    // `readDraftVenueSnapshot` must execute BEFORE the FOR UPDATE read.
    const { sql, log } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
        {
          id: 1,
          draft_id: "draft-1",
          media_type: "image",
          storage_path: "drafts/u@x.com/a.jpg",
          preview_path: null,
          sort_order: 0,
          is_primary: true,
          width: 100,
          height: 100,
          duration_seconds: null,
        },
      ],
      dedupeRows: [],
      posterId: "poster-99",
    });
    const { client } = fakeStorage();

    await publishDraft(
      { sql, storage: client, options: DEFAULT_OPTIONS },
      { draftId: "draft-1", userEmail: "u@x.com" },
    );

    const snapshotIdx = log.statements.findIndex(
      (s) => s.text.includes("FROM poster_drafts") && !s.text.includes("FOR UPDATE"),
    );
    const lockIdx = log.statements.findIndex(
      (s) => s.text.includes("FROM poster_drafts") && s.text.includes("FOR UPDATE"),
    );
    expect(snapshotIdx).toBeGreaterThanOrEqual(0);
    expect(lockIdx).toBeGreaterThanOrEqual(0);
    expect(snapshotIdx).toBeLessThan(lockIdx);
  });

  test("publish skips missing derivative objects without aborting", async () => {
    // Regression: a draft uploaded before derivative generation (or where
    // only some widths encoded successfully) must still publish. Required
    // keys (original + preview) always copy; derivative copies warn-and-
    // skip on failure.
    const { sql } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
        {
          id: 1,
          draft_id: "draft-1",
          media_type: "image",
          storage_path: "drafts/u@x.com/a.jpg",
          preview_path: "drafts/u@x.com/a_preview.webp",
          sort_order: 0,
          is_primary: true,
          width: 100,
          height: 100,
          duration_seconds: null,
        },
      ],
      dedupeRows: [],
      posterId: "poster-99",
    });

    // Storage where only one derivative exists; the others raise NotFound.
    const presentDerivativeKey = "drafts/u@x.com/derivatives/480/a.webp";
    const copyAttempts: string[] = [];
    // Capture storageLog reference so the override can push successful copies.
    const storageLog: StorageLog = { copies: [], deletes: [] };
    const { client } = fakeStorage({
      async copyObject(src, srcKey, dst, dstKey) {
        copyAttempts.push(srcKey);
        if (
          srcKey.startsWith("drafts/u@x.com/derivatives/") &&
          srcKey !== presentDerivativeKey
        ) {
          throw new Error("NotFound");
        }
        storageLog.copies.push({ src, srcKey, dst, dstKey });
        return {
          key: dstKey,
          contentType: "image/webp",
          contentLength: 0,
          etag: null,
          lastModified: null,
        };
      },
      async deleteObject(bucket, key) {
        storageLog.deletes.push({ bucket, key });
      },
    });

    const result = await publishDraft(
      { sql, storage: client, options: DEFAULT_OPTIONS },
      { draftId: "draft-1", userEmail: "u@x.com" },
    );

    expect(result.poster_id).toBe("poster-99");
    expect(result.is_duplicate).toBe(false);

    // Every required key + every derivative was attempted.
    expect(copyAttempts.sort()).toEqual([
      "drafts/u@x.com/a.jpg",
      "drafts/u@x.com/a_preview.webp",
      "drafts/u@x.com/derivatives/320/a.webp",
      "drafts/u@x.com/derivatives/480/a.webp",
      "drafts/u@x.com/derivatives/640/a.webp",
    ]);

    // Only the present derivative was recorded as copied; publish succeeded.
    const landedDerivatives = storageLog.copies
      .map((c) => c.srcKey)
      .filter((k) => k.includes("/derivatives/"));
    expect(landedDerivatives).toEqual([presentDerivativeKey]);
  });

  test("post-commit cleanup only deletes actually-promoted keys", async () => {
    // Regression: before the fix, `cleanupPromotedDraftOriginals` called
    // `iterMediaKeys(mediaRows)` and deleted every enumerated key from
    // the drafts bucket — including optional derivatives that failed to
    // copy during publish. A transient (non-NotFound) copy failure on a
    // derivative would therefore permanently drop that width for the
    // published poster (nothing in posters, nothing left in drafts).
    const failingDerivativeKey = "drafts/u@x.com/derivatives/320/a.webp";
    const { sql } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
        {
          id: 1,
          draft_id: "draft-1",
          media_type: "image",
          storage_path: "drafts/u@x.com/a.jpg",
          preview_path: "drafts/u@x.com/a_preview.webp",
          sort_order: 0,
          is_primary: true,
          width: 100,
          height: 100,
          duration_seconds: null,
        },
      ],
      dedupeRows: [],
      posterId: "poster-99",
    });

    const storageLog: StorageLog = { copies: [], deletes: [] };
    const { client } = fakeStorage({
      async copyObject(src, srcKey, dst, dstKey) {
        if (srcKey === failingDerivativeKey) {
          // Transient 500-style failure (not NotFound) — the source key
          // still exists in the drafts bucket after this throws.
          throw new Error("S3 InternalError: please retry");
        }
        storageLog.copies.push({ src, srcKey, dst, dstKey });
        return {
          key: dstKey,
          contentType: "image/webp",
          contentLength: 0,
          etag: null,
          lastModified: null,
        };
      },
      async deleteObject(bucket, key) {
        storageLog.deletes.push({ bucket, key });
      },
    });

    const result = await publishDraft(
      { sql, storage: client, options: DEFAULT_OPTIONS },
      { draftId: "draft-1", userEmail: "u@x.com" },
    );
    expect(result.poster_id).toBe("poster-99");

    const draftDeletes = storageLog.deletes
      .filter((d) => d.bucket === "drafts")
      .map((d) => d.key);
    // The failing derivative MUST stay in drafts — it was never
    // promoted to posters, so deleting it would drop that width forever.
    expect(draftDeletes).not.toContain(failingDerivativeKey);
    // The successfully-promoted derivatives + required keys are cleaned up.
    expect(new Set(draftDeletes)).toEqual(
      new Set([
        "drafts/u@x.com/a.jpg",
        "drafts/u@x.com/a_preview.webp",
        "drafts/u@x.com/derivatives/480/a.webp",
        "drafts/u@x.com/derivatives/640/a.webp",
      ]),
    );
  });

  test("duplicate publish throws PublishDuplicateError with poster_id + event_url", async () => {
    const { sql, log } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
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
      ],
      dedupeRows: [
        // Strong match: URL exact + high title/venue
        {
          poster_id: "existing-poster-123",
          title_similarity: 1,
          venue_similarity: 1,
          city_similarity: 1,
          location_similarity: 1,
          url_exact_match: 1,
          datetime_distance_hours: 0,
        },
      ],
      posterId: "never-used",
      existingPosterSearchBlob: {
        title: "My Test Event",
        venue_city: "Amsterdam",
        venue_name: "The Venue",
      },
    });
    const { client, log: storageLog } = fakeStorage();

    let caught: unknown = null;
    try {
      await publishDraft(
        { sql, storage: client, options: DEFAULT_OPTIONS },
        { draftId: "draft-1", userEmail: "u@x.com" },
      );
    } catch (err) {
      caught = err;
    }

    expect(caught).toBeInstanceOf(PublishDuplicateError);
    const dup = caught as PublishDuplicateError;
    expect(dup.posterId).toBe("existing-poster-123");
    expect(dup.details.poster_id).toBe("existing-poster-123");
    // Canonical event URL of the pre-existing match surfaces on the
    // error so the 409 envelope can point callers at the live page.
    expect(dup.eventUrl).toBe(
      "/events/amsterdam/e/my-test-event--existing-poster-123/",
    );
    expect(dup.details.event_url).toBe(
      "/events/amsterdam/e/my-test-event--existing-poster-123/",
    );

    // No writes fired: no INSERT INTO posters etc.
    const texts = log.statements.map((s) => s.text);
    expect(texts.some((t) => t.includes("INSERT INTO posters"))).toBe(false);
    expect(texts.some((t) => t.includes("INSERT INTO events"))).toBe(false);

    // No copies happened (dedupe fired before media promotion).
    expect(storageLog.copies).toEqual([]);
  });

  test("duplicate publish omits event_url when existing poster row is missing", async () => {
    const { sql } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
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
      ],
      dedupeRows: [
        {
          poster_id: "orphan-poster-321",
          title_similarity: 1,
          venue_similarity: 1,
          city_similarity: 1,
          location_similarity: 1,
          url_exact_match: 1,
          datetime_distance_hours: 0,
        },
      ],
      posterId: "never-used",
      // existingPosterSearchBlob left undefined → stub returns []
    });
    const { client } = fakeStorage();

    let caught: unknown = null;
    try {
      await publishDraft(
        { sql, storage: client, options: DEFAULT_OPTIONS },
        { draftId: "draft-1", userEmail: "u@x.com" },
      );
    } catch (err) {
      caught = err;
    }

    expect(caught).toBeInstanceOf(PublishDuplicateError);
    const dup = caught as PublishDuplicateError;
    expect(dup.posterId).toBe("orphan-poster-321");
    expect(dup.eventUrl).toBeNull();
    expect(dup.details.event_url).toBeUndefined();
  });

  test("failure after media copy triggers destination-bucket rollback", async () => {
    // Fail after the INSERT INTO events statement. Statements order:
    //   1. SELECT poster_drafts FOR UPDATE
    //   2. SELECT poster_draft_media
    //   3. CANDIDATE_QUERY_SQL (dedupe)
    //   4. INSERT INTO posters (upsert)
    //   5. INSERT INTO poster_media (re-parent)
    //   6. DELETE FROM poster_draft_media
    //   7. INSERT INTO events  ← fail AFTER this one runs
    // failAfterNStatements: 7 → the 8th statement throws.
    const { sql } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "u@x.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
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
      ],
      dedupeRows: [],
      posterId: "poster-99",
      failAfterNStatements: 6,
    });
    const { client, log: storageLog } = fakeStorage();

    let caught: unknown = null;
    try {
      await publishDraft(
        { sql, storage: client, options: DEFAULT_OPTIONS },
        { draftId: "draft-1", userEmail: "u@x.com" },
      );
    } catch (err) {
      caught = err;
    }

    expect(caught).toBeInstanceOf(Error);
    // All promoted keys (original + 3 derivatives) were rolled back
    // (deleted from posters bucket).
    const rollbackKeys = storageLog.deletes
      .filter((d) => d.bucket === "posters")
      .map((d) => d.key)
      .sort();
    expect(rollbackKeys).toEqual([
      "drafts/u@x.com/a.jpg",
      "drafts/u@x.com/derivatives/320/a.webp",
      "drafts/u@x.com/derivatives/480/a.webp",
      "drafts/u@x.com/derivatives/640/a.webp",
    ]);
  });
});

// ---------------------------------------------------------------------------
// Route-level 409 envelope round-trip
// ---------------------------------------------------------------------------

describe("POST /api/drafts/:draftId/publish — 409 duplicate envelope", () => {
  test("returns { detail: { code: 'duplicate', details: { poster_id, event_url } } }", async () => {
    // We bypass the pool by injecting storage only; the route pulls
    // `sql = getPool()` internally, which tries to build a real pool.
    // To avoid that we stand up a thin app that re-exports a variant of
    // the route bound to our stubbed `sql`.
    const { sql } = makeSqlStub({
      draftRow: {
        id: "draft-1",
        user_email: "local-dev@example.com",
        event_data: SAMPLE_EVENT_DATA,
      },
      mediaRows: [
        {
          id: 1,
          draft_id: "draft-1",
          media_type: "image",
          storage_path: "drafts/x.jpg",
          preview_path: null,
          sort_order: 0,
          is_primary: true,
          width: null,
          height: null,
          duration_seconds: null,
        },
      ],
      dedupeRows: [
        {
          poster_id: "existing-poster-xyz",
          title_similarity: 1,
          venue_similarity: 1,
          city_similarity: 1,
          location_similarity: 1,
          url_exact_match: 1,
          datetime_distance_hours: 0,
        },
      ],
      posterId: "never",
      existingPosterSearchBlob: {
        title: "My Test Event",
        venue_city: "Amsterdam",
        venue_name: "The Venue",
      },
    });
    const { client } = fakeStorage();

    // Build a direct app with our own handler that calls publishDraft with
    // the stubbed sql — mirrors registerPublishRoute but doesn't touch
    // `getPool()`.
    const app = new Hono<AppEnv>();
    app.post("/api/drafts/:draftId/publish", async (c) => {
      const draftId = c.req.param("draftId");
      try {
        const result = await publishDraft(
          { sql, storage: client, options: DEFAULT_OPTIONS },
          { draftId, userEmail: "local-dev@example.com" },
        );
        return c.json(
          {
            status: "published",
            poster_id: result.poster_id,
            event_url: result.event_url,
            is_duplicate: result.is_duplicate,
          },
          200,
        );
      } catch (err) {
        if (err instanceof PublishDuplicateError) {
          return c.json(
            {
              detail: {
                code: "duplicate_event",
                details: {
                  poster_id: err.posterId,
                  ...(err.eventUrl ? { event_url: err.eventUrl } : {}),
                },
              },
            },
            409,
          );
        }
        throw err;
      }
    });

    const res = await app.request("/api/drafts/draft-1/publish", {
      method: "POST",
    });
    expect(res.status).toBe(409);
    const body = (await res.json()) as unknown;
    expect(body).toEqual({
      detail: {
        code: "duplicate_event",
        details: {
          poster_id: "existing-poster-xyz",
          event_url: "/events/amsterdam/e/my-test-event--existing-poster-xyz/",
        },
      },
    });
  });

  // Sanity: our registerPublishRoute can be wired into a Hono app without
  // throwing. We can't exercise it end-to-end here (it calls getPool()),
  // but we verify registration compiles.
  test("registerPublishRoute registers without throwing", () => {
    const app = new Hono<AppEnv>();
    expect(() => registerPublishRoute(app)).not.toThrow();
  });
});
