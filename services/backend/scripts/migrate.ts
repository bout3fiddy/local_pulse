#!/usr/bin/env bun
/**
 * Standalone migration runner.
 *
 * Usage: `bun run scripts/migrate.ts`
 *
 * Connects to Postgres and applies pending migrations (advisory-lock coordinated
 * with other Local Pulse services), then exits. CI pre-deploy hooks invoke this
 * before the server.ts boot path to keep Railway health probes off the
 * migration critical path. Bun auto-loads `.env` before process start.
 */

import { closePool, getPool } from "../src/db/pool";
import { runStartupMigrations } from "../src/migrations/runner";

async function main(): Promise<void> {
  const sql = getPool();
  try {
    const applied = await runStartupMigrations(sql, { appliedBy: "backend" });
    if (applied.length === 0) {
      console.log("Migrations up to date (no pending files).");
    } else {
      console.log(`Applied ${applied.length} migration(s):`);
      for (const filename of applied) {
        console.log(`  - ${filename}`);
      }
    }
  } finally {
    await closePool();
  }
}

main().catch((err: unknown) => {
  console.error("Migration failed:", err);
  process.exit(1);
});
