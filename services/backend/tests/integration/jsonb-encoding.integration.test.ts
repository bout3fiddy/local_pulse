/**
 * jsonb-encoding regression — ensures every `search_blob` / events jsonb
 * writer stores a proper jsonb object (not a scalar string) and every
 * jsonb_set chain preserves the object shape.
 *
 * Root bug (Apr 2026): `postgres.js` auto-JSON-encodes any JS string bound
 * to a jsonb-typed parameter. `JSON.stringify(blob)` + `$N::jsonb` silently
 * produced `jsonb_typeof = 'string'` rows that broke every `->>` lookup
 * downstream (landing-grid sort, FTS tsvector, trgm filters) and tripped
 * `jsonb_set` with "cannot set path in scalar" on subsequent edits.
 *
 * These tests exercise the real driver against an ephemeral schema so
 * driver-level encoding changes cannot regress silently. Mocked-sql unit
 * tests cannot catch this class of bug.
 *
 * Gated on `LP_BACKEND_INTEGRATION_TEST_URL` — point at a disposable
 * Postgres. When unset the suite SKIPs (matches the migrations suite).
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import postgres from "postgres";

import { writePosterSearchBlob } from "../../src/services/publish/search-blob";
import { insertEvent } from "../../src/services/publish/events-insert";
import { replaceSearchBlob } from "../../src/db/queries/edit";
import { buildSearchBlobUpdate } from "../../src/services/edit/search-blob-adapter";

const DATABASE_URL = process.env.LP_BACKEND_INTEGRATION_TEST_URL;
const SCHEMA = `jsonb_test_${Date.now()}`;

const describeSkip = DATABASE_URL
  ? describe
  : (name: string, _fn: () => void) => {
      console.warn(
        `[SKIP] ${name} — LP_BACKEND_INTEGRATION_TEST_URL not set. ` +
          "Point it at a disposable Postgres to run.",
      );
    };

describeSkip("jsonb encoding regression (real driver)", () => {
  const sql = postgres(DATABASE_URL as string, {
    max: 2,
    connection: { search_path: SCHEMA },
  });

  beforeAll(async () => {
    await sql.unsafe(`CREATE SCHEMA IF NOT EXISTS ${SCHEMA}`);
    await sql.unsafe(`SET search_path TO ${SCHEMA}`);
    // Minimal shape that matches what the writers target. We don't need
    // the full production schema — just the jsonb columns they write to.
    await sql.unsafe(`
      CREATE TABLE posters (
        poster_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        search_blob jsonb,
        updated_at timestamptz DEFAULT NOW()
      );
      CREATE TABLE events (
        event_id serial PRIMARY KEY,
        poster_id uuid NOT NULL,
        title text NOT NULL,
        description text,
        description_paragraphs text[] DEFAULT '{}',
        performers text[] DEFAULT '{}',
        event_datetime timestamptz,
        event_datetimes timestamptz[],
        event_datetime_ranges jsonb,
        pricing jsonb,
        lineup_text text,
        embed_urls jsonb,
        tags text[] DEFAULT '{}',
        event_type text,
        is_cancelled boolean DEFAULT false,
        is_sold_out boolean DEFAULT false,
        is_postponed boolean DEFAULT false,
        is_safe boolean DEFAULT true
      );
    `);
  });

  afterAll(async () => {
    await sql.unsafe(`DROP SCHEMA IF EXISTS ${SCHEMA} CASCADE`);
    await sql.end({ timeout: 5 });
  });

  test("writePosterSearchBlob stores jsonb OBJECT (not scalar string)", async () => {
    const [{ poster_id }] = await sql.unsafe(
      `INSERT INTO posters(search_blob) VALUES (NULL) RETURNING poster_id`,
    );

    await sql.begin(async (tx) => {
      await writePosterSearchBlob(tx, {
        posterId: poster_id as string,
        blob: {
          title: "Regression Event",
          venue_city: "Utrecht",
          artists: ["Iguana Death Cult"],
          full_text: "Regression Event Utrecht Iguana Death Cult",
        },
      });
    });

    const [row] = await sql.unsafe(
      `SELECT jsonb_typeof(search_blob) AS t,
              search_blob->>'title' AS title,
              search_blob->>'venue_city' AS city
       FROM posters WHERE poster_id = $1`,
      [poster_id],
    );
    expect(row.t).toBe("object");
    expect(row.title).toBe("Regression Event");
    expect(row.city).toBe("Utrecht");
  });

  test("replaceSearchBlob stores jsonb OBJECT", async () => {
    const [{ poster_id }] = await sql.unsafe(
      `INSERT INTO posters(search_blob) VALUES ('{}'::jsonb) RETURNING poster_id`,
    );
    await replaceSearchBlob(sql, poster_id as string, {
      title: "Replace Me",
      tags: ["a", "b"],
    });
    const [row] = await sql.unsafe(
      `SELECT jsonb_typeof(search_blob) AS t,
              search_blob->>'title' AS title,
              jsonb_typeof(search_blob->'tags') AS tags_t
       FROM posters WHERE poster_id = $1`,
      [poster_id],
    );
    expect(row.t).toBe("object");
    expect(row.title).toBe("Replace Me");
    expect(row.tags_t).toBe("array");
  });

  test("insertEvent stores jsonb OBJECTS/ARRAYS on events table", async () => {
    const [{ poster_id }] = await sql.unsafe(
      `INSERT INTO posters(search_blob) VALUES ('{}'::jsonb) RETURNING poster_id`,
    );
    await sql.begin(async (tx) => {
      await insertEvent(tx, {
        posterId: poster_id as string,
        data: {
          title: "Event",
          description: null,
          description_paragraphs: [],
          venue_name: "V",
          venue_city: "Utrecht",
          venue_maps_url: null,
          event_type: "concert",
          performers: [],
          lineup_text: null,
          ticketing_url: null,
          pricing: { free: false, amount: 10, currency: "EUR" },
          event_datetime_ranges: [
            { start: "2026-05-01T20:00:00+02:00", stop: "2026-05-01T23:00:00+02:00" },
          ],
          embed_urls: [{ url: "https://open.spotify.com/artist/x", platform: "spotify" }],
          entities: [],
          is_cancelled: false,
          is_sold_out: false,
          is_postponed: false,
        } as never,
        tags: ["concert"],
      });
    });
    const [row] = await sql.unsafe(
      `SELECT jsonb_typeof(pricing) AS p_t,
              jsonb_typeof(embed_urls) AS e_t,
              jsonb_typeof(event_datetime_ranges) AS r_t,
              pricing->>'amount' AS amount,
              event_datetime_ranges->0->>'start' AS first_start
       FROM events WHERE poster_id = $1`,
      [poster_id],
    );
    expect(row.p_t).toBe("object");
    expect(row.e_t).toBe("array");
    expect(row.r_t).toBe("array");
    expect(row.amount).toBe("10");
    expect(row.first_start).toBe("2026-05-01T20:00:00+02:00");
  });

  test("buildSearchBlobUpdate jsonb_set chain preserves object + key types", async () => {
    const [{ poster_id }] = await sql.unsafe(
      `INSERT INTO posters(search_blob) VALUES ('{"title":"Old","tags":[]}'::jsonb) RETURNING poster_id`,
    );
    const plan = buildSearchBlobUpdate({
      currentBlob: { title: "Old", tags: [] },
      partial: { title: "New", tags: ["x", "y"] },
      startIndex: 1,
    });
    const params = [...plan.params, poster_id];
    await sql.unsafe(
      `UPDATE posters SET ${plan.sqlFragment} WHERE poster_id = $${params.length}`,
      params as unknown as never[],
    );
    const [row] = await sql.unsafe(
      `SELECT jsonb_typeof(search_blob) AS t,
              jsonb_typeof(search_blob->'title') AS title_t,
              search_blob->>'title' AS title,
              jsonb_typeof(search_blob->'tags') AS tags_t,
              search_blob->>'full_text' AS full_text
       FROM posters WHERE poster_id = $1`,
      [poster_id],
    );
    expect(row.t).toBe("object");
    expect(row.title_t).toBe("string");
    expect(row.title).toBe("New");
    expect(row.tags_t).toBe("array");
    expect(typeof row.full_text).toBe("string");
  });
});
