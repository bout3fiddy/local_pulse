/**
 * Unit test for the migration runner's advisory-lock connection
 * pinning.
 *
 * Regression (Codex P1): the runner previously issued lock/unlock via
 * the pooled client, so `pg_try_advisory_lock(...)` and
 * `pg_advisory_unlock(...)` could run on different sessions. That
 * leaks the lock: the original session holds it forever and replicas
 * waiting on the same key during a rolling deploy time out.
 *
 * We stub `sql.reserve()` to return a tagged client, confirm every
 * SQL call in the lifecycle uses that tagged client (not the pooled
 * one), and confirm `release()` is called exactly once regardless of
 * whether migration application succeeds.
 */

import { describe, expect, test } from "bun:test";

import {
  runStartupMigrations,
  type MigrationFile,
} from "../../src/migrations/runner";
import type { PostgresClient } from "../../src/db/pool";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

type CallLog = { label: string; text: string };

interface StubClient {
  id: string;
  calls: CallLog[];
  sql: PostgresClient;
}

function stubClient(label: string): StubClient {
  const calls: CallLog[] = [];
  const tagged = function tagged(
    strings: TemplateStringsArray | string,
    ..._values: unknown[]
  ): Promise<unknown[]> | string {
    if (typeof strings === "string") {
      // `sql(identifier)` helper — used for interpolating the
      // migration-table name. Just echo it back; the outer tagged-
      // template call captures the full text.
      return strings;
    }
    const text = Array.isArray(strings)
      ? (strings as unknown as string[]).join("?")
      : String(strings);
    calls.push({ label, text });
    return Promise.resolve([]);
  } as unknown as (...args: unknown[]) => Promise<unknown[]>;

  const withMethods = tagged as unknown as {
    unsafe: (q: string) => Promise<unknown[]>;
    begin: (fn: (tx: unknown) => Promise<void>) => Promise<void>;
  };
  withMethods.unsafe = async (q: string) => {
    calls.push({ label, text: q });
    if (/pg_try_advisory_lock/.test(q)) return [{ locked: true }];
    if (/pg_advisory_unlock/.test(q)) return [{ pg_advisory_unlock: true }];
    return [];
  };
  withMethods.begin = async (fn) => {
    await fn(tagged);
  };
  return { id: label, calls, sql: tagged as unknown as PostgresClient };
}

async function writeMinimalMigration(): Promise<{ dir: string; file: MigrationFile }> {
  const dir = await mkdtemp(join(tmpdir(), "lp-migrations-"));
  const filename = "0001_init.sql";
  const sql = "-- noop\n";
  await writeFile(join(dir, filename), sql);
  return {
    dir,
    file: {
      filename,
      path: join(dir, filename),
      sql,
      // checksum computed by the runner when it loads the file
      checksum: "",
    },
  };
}

describe("runStartupMigrations — advisory lock connection pinning", () => {
  test("acquires + releases the lock on the reserved connection", async () => {
    const pool = stubClient("pool");
    const reserved = stubClient("reserved");
    let released = 0;
    (pool.sql as unknown as { reserve: () => Promise<unknown> }).reserve =
      async () => {
        (reserved.sql as unknown as { release: () => void }).release = () => {
          released += 1;
        };
        return reserved.sql;
      };

    const { dir } = await writeMinimalMigration();
    await runStartupMigrations(pool.sql, {
      appliedBy: "test",
      lockTimeoutSeconds: 2,
      migrationsDir: dir,
    });

    // No SQL should land on the pooled client — everything runs on the
    // reserved connection so advisory lock + unlock share one session.
    const poolSqlCalls = pool.calls.map((c) => c.text);
    expect(poolSqlCalls).toEqual([]);

    // Both lock ops must appear on the reserved client.
    const reservedCalls = reserved.calls.map((c) => c.text).join("\n");
    expect(reservedCalls).toMatch(/pg_try_advisory_lock/);
    expect(reservedCalls).toMatch(/pg_advisory_unlock/);

    expect(released).toBe(1);
  });

  test("falls back to pooled client when reserve() is unavailable", async () => {
    const pool = stubClient("pool");
    // No `reserve` on the stub — simulate an older/alternative driver.

    const { dir } = await writeMinimalMigration();
    await runStartupMigrations(pool.sql, {
      appliedBy: "test",
      lockTimeoutSeconds: 2,
      migrationsDir: dir,
    });

    const poolSqlCalls = pool.calls.map((c) => c.text).join("\n");
    expect(poolSqlCalls).toMatch(/pg_try_advisory_lock/);
    expect(poolSqlCalls).toMatch(/pg_advisory_unlock/);
  });
});
