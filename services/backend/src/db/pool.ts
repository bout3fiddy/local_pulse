/**
 * Postgres pool singleton (porsager/postgres).
 *
 * Config:
 * - `max` from settings.db.maxPoolSize
 * - `application_name = 'backend'` (or override)
 * - `search_path = public, extensions` so migrations and queries see both schemas
 * - `onnotice` no-op to silence `NOTICE:` logs outside debug mode
 *
 * Callers: `getPool()` returns the singleton; `closePool()` disconnects for
 * graceful shutdown; `resetPoolForTesting()` clears the singleton (unit tests
 * only — do not use in production).
 */

import postgres, { type Sql } from "postgres";

import { getSettings } from "../config/env";

export type PostgresClient = Sql;

let pool: PostgresClient | null = null;

function buildPool(): PostgresClient {
  const settings = getSettings();
  const url = settings.db.url;
  if (!url) {
    throw new Error(
      "DATABASE_URL is required. Set it via env or Secret Manager before boot.",
    );
  }
  return postgres(url, {
    max: settings.db.maxPoolSize,
    connection: {
      application_name: settings.db.applicationName,
      search_path: "public, extensions",
    },
    onnotice: () => {
      /* swallow NOTICE/INFO messages by default */
    },
    // Coerce undefined bound params to null so optional fields in dynamic
    // SQL don't blow up with "undefined is not a valid parameter".
    transform: { undefined: null },
  });
}

export function getPool(): PostgresClient {
  if (pool === null) {
    pool = buildPool();
  }
  return pool;
}

export async function closePool(): Promise<void> {
  if (pool !== null) {
    await pool.end({ timeout: 5 });
    pool = null;
  }
}

export function resetPoolForTesting(): void {
  pool = null;
}
