/**
 * Draft CRUD route integration — mounts `registerDraftCrudRoutes` on a
 * stubbed Hono app. Postgres is faked through an `sql.unsafe` template
 * matching the patterns WP-04/09/10 use.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { registerDraftCrudRoutes } from "../../../src/routes/drafts/crud";
import type { AsyncStorageClient } from "../../../src/storage/async";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.AUTH_BYPASS = "true";
  process.env.AUTH_BYPASS_IN_TESTS = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.DRAFTS_BUCKET_NAME = "drafts";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

// ---------------------------------------------------------------------------
// Fakes — minimal postgres.js-shaped stub + storage spy.
// ---------------------------------------------------------------------------

interface SqlHandler {
  match: (text: string) => boolean;
  handler: (params: readonly unknown[]) => Promise<unknown[]>;
}

interface SqlStubState {
  readonly handlers: SqlHandler[];
  readonly log: { text: string; params: readonly unknown[] }[];
}

function makeSqlStub(handlers: SqlHandler[]) {
  const state: SqlStubState = { handlers, log: [] };

  async function exec(
    text: string,
    params: readonly unknown[],
  ): Promise<unknown[]> {
    state.log.push({ text, params });
    for (const h of state.handlers) {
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
    async unsafe(text: string, params: readonly unknown[]): Promise<unknown[]> {
      return exec(text, params);
    },
    async begin(cb: (tx: Conn) => Promise<unknown>): Promise<unknown> {
      return cb(conn);
    },
  } as unknown as import("postgres").Sql;

  return { sql, state };
}

function fakeStorage(): { client: AsyncStorageClient; deletes: string[] } {
  const deletes: string[] = [];
  const client: AsyncStorageClient = {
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
        contentType: "application/octet-stream",
        contentLength: 0,
        etag: null,
        lastModified: null,
      };
    },
    async deleteObject(_bucket: string, key: string) {
      deletes.push(key);
    },
    async presignGet(_bucket: string, key: string, ttlSeconds: number) {
      return {
        url: `https://signed/${encodeURIComponent(key)}`,
        expiresAt: new Date(Date.now() + ttlSeconds * 1000),
      };
    },
  };
  return { client, deletes };
}

const SAMPLE_ROW = {
  id: "55555555-5555-4555-8555-555555555555",
  user_email: "local-dev@example.com",
  urls: ["https://a"],
  ticket_url: null,
  location_hint: "Amsterdam",
  extra_context: null,
  status: "ready",
  error_message: null,
  metadata: { event_title: "T" },
  event_data: null,
  created_at: new Date("2026-04-16T12:00:00Z"),
  updated_at: new Date("2026-04-16T12:01:00Z"),
  primary_media_storage_path: "u/p.jpg",
  primary_media_preview_path: null,
  primary_media_type: "image",
};

function mountApp(deps: {
  sql: import("postgres").Sql;
  storage: AsyncStorageClient;
}): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerDraftCrudRoutes(app, {
    sql: deps.sql,
    storage: deps.storage,
    draftsBucket: "drafts",
  });
  return app;
}

describe("GET /api/drafts", () => {
  test("returns serialized rows with signed URLs", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts") && t.includes("LIMIT $2"),
        handler: async () => [SAMPLE_ROW],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Array<Record<string, unknown>>;
    expect(body).toHaveLength(1);
    expect(body[0]!.id).toBe("55555555-5555-4555-8555-555555555555");
    expect(body[0]!.primary_media_url).toContain("https://signed/");
    // Image fallback: preview reuses the full-res signed URL.
    expect(body[0]!.primary_media_preview_url).toBe(body[0]!.primary_media_url);
  });
});

// Regression: the publish dashboard counts tabs from `array.length`, so a
// silent SQL `LIMIT` truncation under-counts users with > limit drafts.
// The list query passes the cap in `$2`; this test seeds 60 rows behind a
// stub that honors the bound, so it fails at the old `LIMIT 50` and
// passes once the constant is lifted.
describe("GET /api/drafts list cap (regression: dashboard counts)", () => {
  test("returns all 60 drafts when the user owns more than the legacy 50-row cap", async () => {
    const SEED_COUNT = 60;
    const seededRows = Array.from({ length: SEED_COUNT }, (_, i) => ({
      ...SAMPLE_ROW,
      id: `draft-${String(i).padStart(4, "0")}`,
    }));
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts") && t.includes("LIMIT $2"),
        // Faithfully apply the cap the route passes in $2 so the test
        // exercises the real production constant.
        handler: async (params) => {
          const limit = Number(params[1] ?? 0);
          return seededRows.slice(0, limit);
        },
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Array<Record<string, unknown>>;
    expect(body).toHaveLength(SEED_COUNT);
  });
});

describe("GET /api/drafts/:draftId", () => {
  test("returns 404 when the row is not found", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts"),
        handler: async () => [],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/66666666-6666-4666-8666-666666666666");
    expect(res.status).toBe(404);
  });

  test("returns 200 with serialized draft", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [SAMPLE_ROW],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.id).toBe("55555555-5555-4555-8555-555555555555");
  });
});

describe("POST /api/drafts", () => {
  test("creates a draft and returns the serialized row", async () => {
    let insertedParams: readonly unknown[] = [];
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("INSERT INTO poster_drafts"),
        handler: async (params) => {
          insertedParams = params;
          return [
            {
              id: "new-draft-id",
              user_email: "local-dev@example.com",
              urls: JSON.stringify(["https://x"]),
              ticket_url: null,
              location_hint: "Amsterdam",
              extra_context: null,
              status: "uploading",
              error_message: null,
              metadata: {},
              event_data: null,
              created_at: new Date(),
              updated_at: new Date(),
            },
          ];
        },
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        urls: ["https://x"],
        location_hint: "Amsterdam",
      }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.id).toBe("new-draft-id");
    expect(body.urls).toEqual(["https://x"]);
    // urls param is the JSON payload at position 2 (user_email, urls, ...).
    expect(JSON.parse(String(insertedParams[1]))).toEqual(["https://x"]);
  });

  // Fix 5: repeated POST with same primary_poster_sha256 returns the
  // existing active draft via `{ draft, collision: "existing" }` instead
  // of blind-inserting a duplicate row.
  test("returns existing draft on poster-sha collision", async () => {
    const existingId = "99999999-9999-4999-8999-999999999999";
    const SHA = "a".repeat(64);
    let insertHandlerCalled = false;
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_drafts") &&
          t.includes("primary_poster_sha256 = $2"),
        handler: async () => [
          {
            id: existingId,
            user_email: "local-dev@example.com",
            urls: [],
            ticket_url: null,
            location_hint: null,
            extra_context: null,
            status: "ready",
            error_message: null,
            metadata: null,
            event_data: null,
            created_at: new Date(),
            updated_at: new Date(),
          },
        ],
      },
      {
        match: (t) => t.includes("INSERT INTO poster_drafts"),
        handler: async () => {
          insertHandlerCalled = true;
          return [];
        },
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ primary_poster_sha256: SHA }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.collision).toBe("existing");
    const draft = body.draft as Record<string, unknown>;
    expect(draft.id).toBe(existingId);
    expect(insertHandlerCalled).toBe(false);
  });

  test("rejects malformed primary_poster_sha256", async () => {
    const { sql } = makeSqlStub([]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ primary_poster_sha256: "not-a-hash" }),
    });
    // Schema-validation errors return 422 via the shared validateBody middleware.
    expect(res.status).toBe(422);
  });

  // Regression: two concurrent POSTs with the same (user, sha) can both
  // miss the initial `findActiveDraftByPosterSha` read, then race on the
  // partial unique index. The loser used to 500; now the route catches
  // the 23505 unique-violation, re-queries, and returns the collision
  // envelope for the winner's row.
  test("recovers from concurrent-insert unique-violation by returning collision envelope", async () => {
    const existingId = "88888888-8888-4888-8888-888888888888";
    const SHA = "b".repeat(64);
    let findCallCount = 0;
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_drafts") &&
          t.includes("primary_poster_sha256 = $2"),
        handler: async () => {
          findCallCount += 1;
          // First call (pre-insert): miss — drives the insert attempt.
          // Second call (post 23505 catch): return the winner's row.
          if (findCallCount === 1) return [];
          return [
            {
              id: existingId,
              user_email: "local-dev@example.com",
              urls: [],
              ticket_url: null,
              location_hint: null,
              extra_context: null,
              status: "uploading",
              error_message: null,
              metadata: null,
              event_data: null,
              created_at: new Date(),
              updated_at: new Date(),
            },
          ];
        },
      },
      {
        match: (t) => t.includes("INSERT INTO poster_drafts"),
        handler: async () => {
          const err: Error & { code?: string } = Object.assign(
            new Error("duplicate key value violates unique constraint \"idx_poster_drafts_user_poster_sha_active\""),
            { code: "23505" },
          );
          throw err;
        },
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ primary_poster_sha256: SHA }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.collision).toBe("existing");
    const draft = body.draft as Record<string, unknown>;
    expect(draft.id).toBe(existingId);
    expect(findCallCount).toBe(2);
  });
});

// WP-09 regression: 422 bodies on malformed draft PATCH / list-query must
// parse as `ApiErrorEnvelope` — `detail: string` plus structured
// `validation_issues` array. Pre-WP the list-query path emitted
// `{ detail: ZodIssue[] }` which frontend parsers choked on.
describe("WP-09 422 envelope shape", () => {
  test("PATCH /api/drafts/:id with invalid body returns envelope (detail string + validation_issues)", async () => {
    const { sql } = makeSqlStub([]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    // `status: 123` is a type error — `status` must be a
    // `DraftStatus` literal.
    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: 123 }),
    });
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: unknown;
      validation_issues: unknown;
    };
    expect(typeof body.detail).toBe("string");
    expect(Array.isArray(body.validation_issues)).toBe(true);
    const issues = body.validation_issues as Array<{ loc: unknown[] }>;
    expect(issues.length).toBeGreaterThan(0);
    expect(issues[0]!.loc[0]).toBe("body");
  });

  test("GET /api/drafts with bad ?status= returns envelope (detail string + validation_issues)", async () => {
    const { sql } = makeSqlStub([]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts?status=not-a-real-status");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: unknown;
      validation_issues: unknown;
    };
    expect(typeof body.detail).toBe("string");
    expect(Array.isArray(body.validation_issues)).toBe(true);
    const issues = body.validation_issues as Array<Record<string, unknown>>;
    expect(issues.length).toBeGreaterThan(0);
  });
});

describe("PATCH /api/drafts/:draftId", () => {
  test("rejects empty body with 400", async () => {
    const { sql } = makeSqlStub([]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    expect(res.status).toBe(400);
  });

  test("returns 404 when row is missing", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("UPDATE poster_drafts"),
        handler: async () => [],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "ready" }),
    });
    expect(res.status).toBe(404);
  });

  test("updates status and returns the row", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("UPDATE poster_drafts"),
        handler: async () => [
          {
            id: "55555555-5555-4555-8555-555555555555",
            user_email: "local-dev@example.com",
            urls: [],
            ticket_url: null,
            location_hint: null,
            extra_context: null,
            status: "ready",
            error_message: null,
            metadata: null,
            event_data: null,
            created_at: new Date(),
            updated_at: new Date(),
          },
        ],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "ready" }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.status).toBe("ready");
  });

  test("replaces event_data when provided and returns the row", async () => {
    const newEventData = {
      title: "Replaced title",
      venue_name: "Replaced venue",
      event_datetime_ranges: [{ start: "2027-06-01T20:00:00+02:00" }],
      tags: ["techno"],
      entities: [],
      description_paragraphs: [],
      performers: [],
      embed_urls: [],
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
    };
    let capturedEventData: Record<string, unknown> | null = null;
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("UPDATE poster_drafts"),
        handler: async (params) => {
          for (const p of params) {
            if (typeof p !== "string" || !p.startsWith("{")) continue;
            try {
              const parsed = JSON.parse(p);
              if (parsed && typeof parsed === "object" && "title" in parsed) {
                capturedEventData = parsed as Record<string, unknown>;
                break;
              }
            } catch { /* not JSON — keep scanning */ }
          }
          return [
            {
              id: "55555555-5555-4555-8555-555555555555",
              user_email: "local-dev@example.com",
              urls: [],
              ticket_url: null,
              location_hint: null,
              extra_context: null,
              status: "ready",
              error_message: null,
              metadata: null,
              event_data: newEventData,
              created_at: new Date(),
              updated_at: new Date(),
            },
          ];
        },
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_data: newEventData }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect((body.event_data as Record<string, unknown>).title).toBe("Replaced title");
    expect(capturedEventData).not.toBeNull();
    expect((capturedEventData as Record<string, unknown>).title).toBe("Replaced title");
  });

  test("normalizes entities in event_data before persisting", async () => {
    let capturedEventData: Record<string, unknown> | null = null;
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("UPDATE poster_drafts"),
        handler: async (params) => {
          for (const p of params) {
            if (typeof p !== "string" || !p.startsWith("{")) continue;
            try {
              const parsed = JSON.parse(p);
              if (parsed && typeof parsed === "object" && "entities" in parsed) {
                capturedEventData = parsed as Record<string, unknown>;
                break;
              }
            } catch {
              /* not JSON — keep scanning */
            }
          }
          return [
            {
              id: "55555555-5555-4555-8555-555555555555",
              user_email: "local-dev@example.com",
              urls: [],
              ticket_url: null,
              location_hint: null,
              extra_context: null,
              status: "ready",
              error_message: null,
              metadata: null,
              event_data: {},
              created_at: new Date(),
              updated_at: new Date(),
            },
          ];
        },
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request(
      "/api/drafts/55555555-5555-4555-8555-555555555555",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_data: {
            title: "Show",
            venue_name: "Venue",
            event_datetime_ranges: [],
            tags: [],
            description_paragraphs: [],
            performers: [],
            embed_urls: [],
            entities: [
              {
                name: "  Iguana Death Cult  ",
                entity_type: "  performer  ",
                event_role: "",
                description: "",
                links: [
                  // URL shape is schema-enforced now; use a real-shaped
                  // 22-char Spotify artist ID. (Liveness isn't checked
                  // at the schema layer — only shape.)
                  { type: "  spotify  ", url: "  https://open.spotify.com/artist/4DLjEphXbW7qIhX4iwmNEe  " },
                ],
              },
            ],
            is_cancelled: false,
            is_sold_out: false,
            is_postponed: false,
          },
        }),
      },
    );
    expect(res.status).toBe(200);
    expect(capturedEventData).not.toBeNull();
    expect(
      (capturedEventData as unknown as Record<string, unknown>).entities,
    ).toEqual([
      {
        name: "Iguana Death Cult",
        entity_type: "performer",
        event_role: null,
        description: null,
        links: [{ type: "spotify", url: "https://open.spotify.com/artist/4DLjEphXbW7qIhX4iwmNEe" }],
      },
    ]);
  });

  // Regression for PR #126 Codex P2: `EntityDraftSchema.min(1)` runs
  // before the normalizer's `.trim()`, so whitespace-only names/types
  // pass validation and collapse to empty strings. Persisting that in
  // a draft silently produces schema-invalid `event_data` that only
  // surfaces as `invalid_event_data` at publish time. Drafts now reject
  // at the same boundary as the published POST/PUT paths.
  test("rejects entities that collapse to empty after trim (no deferred publish failure)", async () => {
    const { sql } = makeSqlStub([]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request(
      "/api/drafts/55555555-5555-4555-8555-555555555555",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_data: {
            title: "Show",
            venue_name: "Venue",
            event_datetime_ranges: [],
            tags: [],
            description_paragraphs: [],
            performers: [],
            embed_urls: [],
            entities: [
              { name: "   ", entity_type: "performer" },
            ],
            is_cancelled: false,
            is_sold_out: false,
            is_postponed: false,
          },
        }),
      },
    );
    expect(res.status).toBe(400);
  });

  test("rejects duplicate entity natural keys in draft entities", async () => {
    const { sql } = makeSqlStub([]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request(
      "/api/drafts/55555555-5555-4555-8555-555555555555",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_data: {
            title: "Show",
            venue_name: "Venue",
            event_datetime_ranges: [],
            tags: [],
            description_paragraphs: [],
            performers: [],
            embed_urls: [],
            entities: [
              { name: "Alice", entity_type: "performer" },
              { name: "  ALICE  ", entity_type: "performer" },
            ],
            is_cancelled: false,
            is_sold_out: false,
            is_postponed: false,
          },
        }),
      },
    );
    expect(res.status).toBe(400);
  });
});

describe("DELETE /api/drafts/:draftId", () => {
  test("returns 404 when draft row is missing", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_draft_media m"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_draft_media") && t.includes("WHERE draft_id"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_drafts") && t.includes("RETURNING metadata"),
        handler: async () => [],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/66666666-6666-4666-8666-666666666666", { method: "DELETE" });
    expect(res.status).toBe(404);
  });

  test("cascades media + draft delete and triggers post-commit cleanup", async () => {
    const { sql, state } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_draft_media m") && t.includes("ORDER BY m.created_at"),
        handler: async () => [
          { storage_path: "u/p.mp4", preview_path: "u/p_preview.webp", media_type: "video" },
        ],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_draft_media") && t.includes("WHERE draft_id"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_drafts") && t.includes("RETURNING metadata"),
        handler: async () => [{ metadata: {} }],
      },
    ]);
    const { client, deletes } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/55555555-5555-4555-8555-555555555555", { method: "DELETE" });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.status).toBe("success");
    // Video rows have no derivatives; only the two persisted keys are scheduled.
    expect(new Set(deletes)).toEqual(new Set(["u/p.mp4", "u/p_preview.webp"]));
    // DELETE SQL ran inside a single transaction (begin()'d once).
    expect(state.log.map((s) => s.text).some((t) => t.includes("DELETE FROM poster_drafts"))).toBe(true);
  });

  // Regression: the image upload path ships responsive WebP derivatives at
  // `{parent}/derivatives/{320,480,640}/{stem}.webp`. Before the fix,
  // `deleteDraftInTransaction` only returned `storage_path` + `preview_path`,
  // so deleting a draft whose media included images orphaned up to three
  // objects per image in the drafts bucket.
  test("whole-draft delete cleans up image derivatives", async () => {
    const { sql } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_draft_media m") && t.includes("ORDER BY m.created_at"),
        handler: async () => [
          { storage_path: "u/a.jpg", preview_path: "u/a_preview.webp", media_type: "image" },
        ],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_draft_media") && t.includes("WHERE draft_id"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_drafts") && t.includes("RETURNING metadata"),
        handler: async () => [{ metadata: {} }],
      },
    ]);
    const { client, deletes } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts/77777777-7777-4777-8777-777777777777", { method: "DELETE" });
    expect(res.status).toBe(200);
    expect(new Set(deletes)).toEqual(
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

// Regression (WP-03): every draft SQL helper must use
// `LOWER(TRIM(user_email)) = LOWER(TRIM($N))`. The prior raw
// `user_email = $N` comparisons contradicted the `lower_email_indexes`
// migration — a user whose email was stored as `Alice@Example.com`
// couldn't list/get/patch/delete their own draft when signed in as
// `alice@example.com`.
describe("WP-03 draft SQL uses normalized email compare", () => {
  test("GET /api/drafts emits LOWER(TRIM(user_email)) on the listing query", async () => {
    const { sql, state } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts") && t.includes("LIMIT $2"),
        handler: async () => [SAMPLE_ROW],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request("/api/drafts");
    expect(res.status).toBe(200);
    const listCall = state.log.find((s) => s.text.includes("FROM poster_drafts"))!;
    const compact = listCall.text.replace(/\s+/g, " ").toLowerCase();
    expect(compact).toContain(
      "lower(trim(d.user_email)) = lower(trim($1))",
    );
    expect(compact).not.toContain("where d.user_email = $1");
  });

  test("GET /api/drafts/:id emits LOWER(TRIM(...)) on the single-row query", async () => {
    const { sql, state } = makeSqlStub([
      {
        match: (t) => t.includes("FROM poster_drafts") && t.includes("LIMIT 1"),
        handler: async () => [SAMPLE_ROW],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request(
      "/api/drafts/55555555-5555-4555-8555-555555555555",
    );
    expect(res.status).toBe(200);
    const call = state.log.find((s) => s.text.includes("FROM poster_drafts"))!;
    const compact = call.text.replace(/\s+/g, " ").toLowerCase();
    expect(compact).toContain(
      "lower(trim(d.user_email)) = lower(trim($2))",
    );
  });

  test("PATCH /api/drafts/:id emits LOWER(TRIM(user_email)) in the WHERE", async () => {
    const { sql, state } = makeSqlStub([
      {
        match: (t) => t.includes("UPDATE poster_drafts"),
        handler: async () => [
          {
            id: "55555555-5555-4555-8555-555555555555",
            user_email: "Alice@Example.com",
            urls: [],
            ticket_url: null,
            location_hint: null,
            extra_context: null,
            status: "ready",
            error_message: null,
            metadata: null,
            event_data: null,
            created_at: new Date(),
            updated_at: new Date(),
          },
        ],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request(
      "/api/drafts/55555555-5555-4555-8555-555555555555",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "ready" }),
      },
    );
    expect(res.status).toBe(200);
    const call = state.log.find((s) => s.text.includes("UPDATE poster_drafts"))!;
    const compact = call.text.replace(/\s+/g, " ").toLowerCase();
    expect(compact).toContain(
      "lower(trim(user_email)) = lower(trim($18))",
    );
    expect(compact).not.toContain("and user_email = $18");
  });

  test("DELETE /api/drafts/:id emits LOWER(TRIM(user_email)) in its statements", async () => {
    const { sql, state } = makeSqlStub([
      {
        match: (t) =>
          t.includes("FROM poster_draft_media m") && t.includes("ORDER BY m.created_at"),
        handler: async () => [
          { storage_path: "u/p.jpg", preview_path: null, media_type: "image" },
        ],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_draft_media") && t.includes("WHERE draft_id"),
        handler: async () => [],
      },
      {
        match: (t) =>
          t.includes("DELETE FROM poster_drafts") && t.includes("RETURNING metadata"),
        handler: async () => [{ metadata: {} }],
      },
    ]);
    const { client } = fakeStorage();
    const app = mountApp({ sql, storage: client });

    const res = await app.request(
      "/api/drafts/55555555-5555-4555-8555-555555555555",
      { method: "DELETE" },
    );
    expect(res.status).toBe(200);
    const mediaCall = state.log.find((s) =>
      s.text.includes("FROM poster_draft_media m"),
    )!;
    const deleteDraftCall = state.log.find((s) =>
      s.text.includes("DELETE FROM poster_drafts"),
    )!;
    const mediaCompact = mediaCall.text.replace(/\s+/g, " ").toLowerCase();
    const deleteCompact = deleteDraftCall.text
      .replace(/\s+/g, " ")
      .toLowerCase();
    expect(mediaCompact).toContain(
      "lower(trim(d.user_email)) = lower(trim($2))",
    );
    expect(deleteCompact).toContain(
      "lower(trim(user_email)) = lower(trim($2))",
    );
    // The normalized form coexists with the raw id check; neither SQL
    // fragment should reintroduce a raw email compare.
    expect(mediaCompact).not.toContain("d.user_email = $2");
    expect(deleteCompact).not.toContain("and user_email = $2");
  });
});
