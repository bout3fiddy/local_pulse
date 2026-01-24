import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { loadConfig } from './config.js';
import { ensureDir, readJson, writeJson } from './lib/files.js';
import { gatewayApplyPacket, gatewayCreatePoster } from './tools/gateway.js';

function repoRoot(): string {
  if (process.env.REPO_ROOT && process.env.REPO_ROOT.trim().length > 0) return process.env.REPO_ROOT.trim();
  return resolve(fileURLToPath(new URL('../../../../', import.meta.url)));
}

function parseArgs(argv: string[]): {
  runId: string | null;
  db?: string;
  databaseUrl?: string;
  forceNew?: boolean;
} {
  let runId: string | null = null;
  let db: string | undefined;
  let databaseUrl: string | undefined;
  let forceNew = false;

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if ((arg === '--run-id' || arg === '--run') && argv[i + 1]) {
      runId = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--db' && argv[i + 1]) {
      db = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--database-url' && argv[i + 1]) {
      databaseUrl = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--force-new') {
      forceNew = true;
      continue;
    }
    if (!arg.startsWith('-') && !runId) {
      runId = arg;
    }
  }

  return { runId, db, databaseUrl, forceNew };
}

function resolveDatabaseUrl(db: string | undefined, explicitUrl: string | undefined): string | null {
  if (explicitUrl) return explicitUrl;
  if (!db || db === 'local') return process.env.DATABASE_URL ?? null;
  if (db === 'prod') return process.env.DATABASE_URL_PROD ?? process.env.PROD_DATABASE_URL ?? null;
  return null;
}

async function main() {
  const { runId, db, databaseUrl, forceNew } = parseArgs(process.argv.slice(2));
  if (!runId) {
    console.error('Usage: bun run ingest:apply -- <run_id> [--db local|prod] [--database-url <url>] [--force-new]');
    process.exit(2);
  }

  const cfg = loadConfig();
  const root = repoRoot();
  const runRoot = join(root, cfg.runDirRoot);
  const runDir = join(runRoot, runId);

  const packetPath = join(runDir, 'agentic_packet.json');
  const reportPath = join(runDir, 'quality_report.json');
  const packet = await readJson(packetPath);
  const report = await readJson(reportPath);

  const imagePath = report?.image_path;
  if (!imagePath) {
    throw new Error('quality_report.json missing image_path; cannot apply');
  }

  const targetDb = resolveDatabaseUrl(db, databaseUrl);
  if (!targetDb) {
    throw new Error('No database URL found. Provide --database-url or set DATABASE_URL/DATABASE_URL_PROD');
  }

  await ensureDir(runDir);

  const created = await gatewayCreatePoster({
    imagePath,
    uploadedBy: cfg.adminEmail,
    publish: false,
    forceNew: !!forceNew,
    databaseUrl: targetDb
  });
  await writeJson(join(runDir, '15_create_poster.json'), created);

  if (created.duplicate && !forceNew) {
    console.log(
      JSON.stringify(
        {
          status: 'duplicate',
          run_id: runId,
          poster_id: created.existing_poster_id,
          similarity: created.similarity,
          message: 'Duplicate detected; re-run with --force-new to ingest anyway.'
        },
        null,
        2
      )
    );
    return;
  }

  const posterId = created.poster_id ?? created.existing_poster_id;
  if (!posterId) {
    throw new Error('create-poster did not return a poster_id');
  }

  packet.poster_id = posterId;

  const applyResult = await gatewayApplyPacket({ packet, runDir, databaseUrl: targetDb });
  await writeJson(join(runDir, '16_apply_result.json'), applyResult);

  console.log(
    JSON.stringify(
      {
        status: 'applied',
        run_id: runId,
        poster_id: posterId,
        db: db ?? 'local',
        apply_result: applyResult
      },
      null,
      2
    )
  );
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
