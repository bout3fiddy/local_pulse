#!/usr/bin/env bun
/**
 * One-shot perf probe for the RRF hybrid search path.
 *
 * Not part of CI. Point `DATABASE_URL` at a seeded environment, pass
 * a `--query` (defaults to "jazz"), and this hits `searchEvents` 100
 * times, recording wall-clock latency. Prints p50/p95/p99 plus the
 * row count from the first call (sanity check that the query returned
 * something). Use it during the cutover runbook to catch any ORM/SQL
 * regression before traffic flips.
 *
 * Usage:
 *   DATABASE_URL=postgres://… bun run scripts/perf-search.ts --query jazz --iters 100
 */

import { getPool } from "../src/db/pool";
import { searchEvents } from "../src/services/events/read-service";

interface Args {
  query: string;
  iters: number;
}

function parseArgs(argv: readonly string[]): Args {
  let query = "jazz";
  let iters = 100;
  for (let i = 0; i < argv.length; i++) {
    const flag = argv[i];
    if (flag === "--query") {
      const next = argv[i + 1];
      if (next !== undefined) {
        query = next;
        i += 1;
      }
    } else if (flag === "--iters") {
      const next = argv[i + 1];
      if (next !== undefined) {
        iters = Number.parseInt(next, 10) || iters;
        i += 1;
      }
    }
  }
  return { query, iters };
}

function percentile(sortedMs: number[], p: number): number {
  if (sortedMs.length === 0) return 0;
  const idx = Math.min(
    sortedMs.length - 1,
    Math.floor((sortedMs.length - 1) * p),
  );
  return sortedMs[idx]!;
}

async function main(): Promise<void> {
  const args = parseArgs(process.argv.slice(2));
  const sql = getPool();
  const samples: number[] = [];
  let firstCount = 0;
  for (let i = 0; i < args.iters; i++) {
    const t0 = performance.now();
    const results = await searchEvents({
      sql,
      query: args.query,
      limit: 20,
    });
    const t1 = performance.now();
    samples.push(t1 - t0);
    if (i === 0) firstCount = results.length;
  }
  samples.sort((a, b) => a - b);
  const p50 = percentile(samples, 0.5);
  const p95 = percentile(samples, 0.95);
  const p99 = percentile(samples, 0.99);
  const mean = samples.reduce((n, v) => n + v, 0) / samples.length;
  console.log(
    JSON.stringify(
      {
        query: args.query,
        iters: args.iters,
        first_call_rows: firstCount,
        mean_ms: Number(mean.toFixed(2)),
        p50_ms: Number(p50.toFixed(2)),
        p95_ms: Number(p95.toFixed(2)),
        p99_ms: Number(p99.toFixed(2)),
      },
      null,
      2,
    ),
  );
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
