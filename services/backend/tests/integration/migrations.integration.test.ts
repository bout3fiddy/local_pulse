/**
 * Migration runner integration test.
 *
 * Requires a reachable Postgres (DATABASE_URL env var) that the test is
 * allowed to mutate. CI provides one via `services:` docker-compose; when the
 * env var is unset the whole suite SKIPs.
 *
 * We run migrations twice against an ephemeral schema to prove:
 *   1. A fresh database ends up with `schema_migrations` row count == number
 *      of SQL files.
 *   2. A second run is a no-op.
 *   3. Checksum mismatch against an already-applied file raises.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import postgres from "postgres";

import {
  SchemaMigrationError,
  loadMigrationFiles,
  runStartupMigrations,
} from "../../src/migrations/runner";

// This integration test needs a DEDICATED, EMPTY Postgres instance. The
// runner writes to `public.schema_migrations` globally (shared with other
// services); pointing it at a populated dev DB would reuse existing rows.
// The test harness requires `LP_BACKEND_MIGRATIONS_TEST_URL` to be set
// explicitly so a developer cannot accidentally run it against the
// production clone.
const DATABASE_URL = process.env.LP_BACKEND_MIGRATIONS_TEST_URL;
const SCHEMA = "public";

const describeSkip = DATABASE_URL
  ? describe
  : (name: string, _fn: () => void) => {
      console.warn(
        `[SKIP] ${name} — LP_BACKEND_MIGRATIONS_TEST_URL not set. ` +
          "Point it at a disposable Postgres to run.",
      );
    };

describeSkip("migrations against ephemeral Postgres", () => {
  const sql = postgres(DATABASE_URL as string, {
    max: 2,
    connection: { search_path: SCHEMA },
  });

  beforeAll(async () => {
    await sql.unsafe(
      `CREATE SCHEMA IF NOT EXISTS ${SCHEMA}; CREATE EXTENSION IF NOT EXISTS pgcrypto;`,
    );
  });

  afterAll(async () => {
    await sql.end({ timeout: 5 });
  });

  test("applies all migrations on first run; no-op on second", async () => {
    const files = await loadMigrationFiles();
    const first = await runStartupMigrations(sql, { appliedBy: "backend-test" });
    expect(first.length).toBe(files.length);

    const second = await runStartupMigrations(sql, { appliedBy: "backend-test" });
    expect(second).toEqual([]);
  });

  test("raises on checksum mismatch", async () => {
    // Poison an applied-row checksum and ensure the runner rejects.
    const [first] = await loadMigrationFiles();
    await sql`
      UPDATE public.schema_migrations
      SET checksum = 'deadbeef'
      WHERE filename = ${first.filename}
    `;
    await expect(
      runStartupMigrations(sql, { appliedBy: "backend-test" }),
    ).rejects.toBeInstanceOf(SchemaMigrationError);
    // Restore so teardown is clean.
    await sql`
      UPDATE public.schema_migrations
      SET checksum = ${first.checksum}
      WHERE filename = ${first.filename}
    `;
  });
});
