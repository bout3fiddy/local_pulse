/**
 * Migration runner.
 *
 * Uses Postgres advisory lock key `6468196066741523721n` (BigInt). The
 * `public.schema_migrations` table has columns `filename`, `checksum`,
 * `applied_by`, `applied_at`.
 *
 * Contract:
 *   - Reads `platform/database/postgres/migrations/*.sql` sorted by filename.
 *   - Inserts rows with `applied_by = 'backend'`.
 *   - Throws on checksum mismatch for an already-applied file.
 *   - Acquires the lock with `pg_try_advisory_lock` polled up to
 *     `lockTimeoutSeconds`, then releases on finally.
 */

import { createHash } from "node:crypto";
import { readFile, readdir } from "node:fs/promises";
import { resolve as resolvePath } from "node:path";

import type { PostgresClient } from "../db/pool";

import { hasExecutableSql, splitSqlStatements } from "./splitter";

export const ADVISORY_LOCK_KEY = 6_468_196_066_741_523_721n;
/** Serialized form for postgres.js (driver does not accept raw bigint). */
const ADVISORY_LOCK_KEY_SQL = ADVISORY_LOCK_KEY.toString();
export const MIGRATION_TABLE_NAME = "schema_migrations";
export const MIGRATION_TABLE_FQN = `public.${MIGRATION_TABLE_NAME}`;
export const MIGRATION_SEARCH_PATH = "public, extensions";
const DEFAULT_LOCK_TIMEOUT_SECONDS = 30;
const LOCK_POLL_INTERVAL_MS = 250;

export class SchemaMigrationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SchemaMigrationError";
  }
}

export class SchemaMigrationLockTimeoutError extends SchemaMigrationError {
  constructor(message: string) {
    super(message);
    this.name = "SchemaMigrationLockTimeoutError";
  }
}

export interface MigrationFile {
  filename: string;
  path: string;
  checksum: string;
  sql: string;
}

/** Locate the shared platform migrations directory. */
export function resolveMigrationsDir(): string {
  const envOverride = process.env.LP_MIGRATIONS_DIR;
  if (envOverride && envOverride.trim().length > 0) {
    return resolvePath(envOverride);
  }
  // services/backend/src/migrations/runner.ts -> repo root ../../../..
  return resolvePath(
    import.meta.dir ?? __dirname,
    "..",
    "..",
    "..",
    "..",
    "platform",
    "database",
    "postgres",
    "migrations",
  );
}

export async function loadMigrationFiles(
  dir: string = resolveMigrationsDir(),
): Promise<MigrationFile[]> {
  let entries: string[];
  try {
    entries = await readdir(dir);
  } catch (err) {
    throw new SchemaMigrationError(
      `Could not read migrations directory ${dir}: ${(err as Error).message}`,
    );
  }
  const sqlFiles = entries.filter((f) => f.endsWith(".sql")).sort();
  if (sqlFiles.length === 0) {
    throw new SchemaMigrationError(`No SQL migrations found in ${dir}`);
  }
  return Promise.all(
    sqlFiles.map(async (filename) => {
      const path = resolvePath(dir, filename);
      const buffer = await readFile(path);
      return {
        filename,
        path,
        sql: buffer.toString("utf8"),
        checksum: createHash("sha256").update(buffer).digest("hex"),
      };
    }),
  );
}

async function acquireAdvisoryLock(
  sql: PostgresClient,
  timeoutSeconds: number,
): Promise<void> {
  const deadline = Date.now() + timeoutSeconds * 1000;
  const query = `SELECT pg_try_advisory_lock(${ADVISORY_LOCK_KEY_SQL}::bigint) AS locked`;
  while (Date.now() < deadline) {
    const rows = (await sql.unsafe(query)) as unknown as Array<{
      locked: boolean;
    }>;
    if (rows[0]?.locked) {
      return;
    }
    await new Promise((r) => setTimeout(r, LOCK_POLL_INTERVAL_MS));
  }
  throw new SchemaMigrationLockTimeoutError(
    `Timed out waiting for advisory lock for ${MIGRATION_TABLE_FQN}.`,
  );
}

async function releaseAdvisoryLock(sql: PostgresClient): Promise<void> {
  await sql.unsafe(
    `SELECT pg_advisory_unlock(${ADVISORY_LOCK_KEY_SQL}::bigint)`,
  );
}

async function ensureMigrationTable(sql: PostgresClient): Promise<void> {
  await sql.unsafe(`
    CREATE TABLE IF NOT EXISTS ${MIGRATION_TABLE_FQN} (
      filename TEXT PRIMARY KEY,
      checksum TEXT NOT NULL,
      applied_by TEXT NOT NULL,
      applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
  `);
}

async function fetchAppliedMigrations(
  sql: PostgresClient,
): Promise<Map<string, string>> {
  const rows = await sql<{ filename: string; checksum: string }[]>`
    SELECT filename, checksum FROM ${sql(MIGRATION_TABLE_FQN)}
  `;
  const map = new Map<string, string>();
  for (const row of rows) {
    map.set(String(row.filename), String(row.checksum));
  }
  return map;
}

async function applyOne(
  sql: PostgresClient,
  migration: MigrationFile,
  appliedBy: string,
): Promise<void> {
  const runStatements = async (tx: PostgresClient): Promise<void> => {
    if (hasExecutableSql(migration.sql)) {
      for (const statement of splitSqlStatements(migration.sql)) {
        await tx.unsafe(statement);
      }
    }
    await tx`
      INSERT INTO ${tx(MIGRATION_TABLE_FQN)} (filename, checksum, applied_by)
      VALUES (${migration.filename}, ${migration.checksum}, ${appliedBy})
    `;
  };

  // We run migrations on either the main pool OR a reserved connection
  // held for the session-scoped advisory lock in `runStartupMigrations`.
  // postgres-js 3.x attaches `.begin()` only to the top-level pool — the
  // inner `Sql(handler)` returned by `reserve()` doesn't expose it.
  //
  //   - Pool: use `.begin(fn)` so the driver pins a single connection for
  //     the transaction. Raw `unsafe("BEGIN")` on a pool can dispatch
  //     BEGIN/DDL/COMMIT across different connections, silently breaking
  //     per-migration atomicity.
  //   - Reserved: `.begin` doesn't exist, but the caller already pinned
  //     the physical connection via `reserve()`, so explicit
  //     BEGIN/COMMIT/ROLLBACK through `unsafe()` is atomic.
  const begin = (sql as unknown as {
    begin?: <T>(fn: (tx: PostgresClient) => Promise<T>) => Promise<T>;
  }).begin;
  if (typeof begin === "function") {
    await begin.call(sql, runStatements);
    return;
  }

  await sql.unsafe("BEGIN");
  try {
    await runStatements(sql);
    await sql.unsafe("COMMIT");
  } catch (err) {
    await sql.unsafe("ROLLBACK").catch(() => {
      // Rollback failure is non-fatal — the original error is what we
      // need to surface up the stack.
    });
    throw err;
  }
}

export interface RunMigrationsOptions {
  readonly appliedBy?: string;
  readonly lockTimeoutSeconds?: number;
  readonly migrationsDir?: string;
}

/**
 * Apply pending migrations. Returns the filenames applied in this run (empty
 * array on a no-op). Throws on checksum mismatch or lock timeout.
 *
 * The entire migration lifecycle (acquire advisory lock → apply →
 * release lock) runs on a single reserved connection. The previous
 * implementation issued lock/unlock through the pool, so multi-
 * connection pools could unlock on a different session than the one
 * holding the lock — leaking the lock and deadlocking other replicas
 * waiting on the same key during a rolling deploy.
 */
export async function runStartupMigrations(
  sql: PostgresClient,
  options: RunMigrationsOptions = {},
): Promise<string[]> {
  const appliedBy = options.appliedBy ?? "backend";
  const lockTimeout =
    options.lockTimeoutSeconds ?? DEFAULT_LOCK_TIMEOUT_SECONDS;
  const migrations = await loadMigrationFiles(
    options.migrationsDir ?? resolveMigrationsDir(),
  );

  const reserve = (sql as unknown as {
    reserve?: () => Promise<
      PostgresClient & { release(): void | Promise<void> }
    >;
  }).reserve;
  const reserved = typeof reserve === "function"
    ? await reserve.call(sql)
    : null;
  const conn: PostgresClient = reserved ?? sql;
  try {
    await acquireAdvisoryLock(conn, lockTimeout);
    try {
      await ensureMigrationTable(conn);
      await conn.unsafe(`SET search_path TO ${MIGRATION_SEARCH_PATH}`);
      const applied = await fetchAppliedMigrations(conn);
      const ran: string[] = [];
      for (const migration of migrations) {
        const existingChecksum = applied.get(migration.filename);
        if (existingChecksum !== undefined) {
          if (existingChecksum !== migration.checksum) {
            throw new SchemaMigrationError(
              `Applied migration checksum mismatch for ${migration.filename}.`,
            );
          }
          continue;
        }
        await applyOne(conn, migration, appliedBy);
        ran.push(migration.filename);
      }
      return ran;
    } finally {
      await releaseAdvisoryLock(conn);
    }
  } finally {
    if (reserved) {
      await reserved.release();
    }
  }
}

/**
 * Verify the database schema matches the repo's migration head.
 */
export async function verifySchemaCurrent(
  sql: PostgresClient,
  options: { serviceName: string; migrationsDir?: string },
): Promise<void> {
  const migrations = await loadMigrationFiles(
    options.migrationsDir ?? resolveMigrationsDir(),
  );
  const expected = new Map(migrations.map((m) => [m.filename, m.checksum]));

  const tableExistsRows = await sql<{ exists: boolean }[]>`
    SELECT to_regclass(${MIGRATION_TABLE_FQN}) IS NOT NULL AS exists
  `;
  if (!tableExistsRows[0]?.exists) {
    throw new SchemaMigrationError(
      `${options.serviceName} cannot start because ${MIGRATION_TABLE_FQN} is missing.`,
    );
  }

  const applied = await fetchAppliedMigrations(sql);
  const missing = [...expected.keys()].filter((f) => !applied.has(f));
  if (missing.length > 0) {
    throw new SchemaMigrationError(
      `${options.serviceName} cannot start because database migrations are pending. ` +
        `Missing head migration: ${missing[missing.length - 1]}.`,
    );
  }

  for (const [filename, checksum] of expected.entries()) {
    const actual = applied.get(filename);
    if (actual !== checksum) {
      throw new SchemaMigrationError(
        `${options.serviceName} cannot start because migration checksums do not match for ${filename}.`,
      );
    }
  }

  const appliedOnly = [...applied.keys()]
    .filter((f) => !expected.has(f))
    .sort();
  if (appliedOnly.length > 0) {
    throw new SchemaMigrationError(
      `${options.serviceName} cannot start because the database is ahead of this branch. ` +
        `Unknown applied migration: ${appliedOnly[0]}.`,
    );
  }
}
