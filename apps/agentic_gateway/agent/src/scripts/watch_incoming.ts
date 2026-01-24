import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, watch } from 'node:fs';
import { mkdir, stat, writeFile } from 'node:fs/promises';
import { basename, extname, isAbsolute, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

import { loadRootEnv } from '../lib/env.js';

type WatchConfig = {
  incomingDir: string;
  agentRoot: string;
  markerDir: string;
  stableMs: number;
  checkMs: number;
};

const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.tif', '.tiff']);

function repoRoot(): string {
  const envRoot = process.env.REPO_ROOT?.trim();
  if (envRoot) return envRoot;
  return resolve(fileURLToPath(new URL('../../../../../', import.meta.url)));
}

function parseArgs(argv: string[], root: string): WatchConfig {
  let incomingDir = process.env.INCOMING_DIR?.trim() || 'incoming';
  let stableMs = 1500;
  let checkMs = 500;
  const runsRoot = process.env.AGENTIC_RUNS_DIR?.trim() || '.agentic_runs';

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if ((arg === '--dir' || arg === '--incoming') && argv[i + 1]) {
      incomingDir = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--stable-ms' && argv[i + 1]) {
      stableMs = Number(argv[i + 1]);
      i += 1;
      continue;
    }
    if (arg === '--check-ms' && argv[i + 1]) {
      checkMs = Number(argv[i + 1]);
      i += 1;
      continue;
    }
  }

  const resolvedIncoming = isAbsolute(incomingDir) ? incomingDir : resolve(root, incomingDir);
  const resolvedRunsRoot = isAbsolute(runsRoot) ? runsRoot : resolve(root, runsRoot);
  const agentRoot = join(root, 'apps', 'agentic_gateway', 'agent');
  const markerDir = join(resolvedRunsRoot, '_prepared');
  return { incomingDir: resolvedIncoming, agentRoot, markerDir, stableMs, checkMs };
}

function markerPath(markerDir: string, filePath: string): string {
  const hash = createHash('sha256').update(filePath).digest('hex');
  return join(markerDir, `${hash}.json`);
}

function isImageFile(filePath: string): boolean {
  const ext = extname(filePath).toLowerCase();
  if (!ext || !IMAGE_EXTS.has(ext)) return false;
  if (basename(filePath).startsWith('.')) return false;
  return true;
}

async function delay(ms: number): Promise<void> {
  await new Promise((resolveDelay) => setTimeout(resolveDelay, ms));
}

async function waitForStableFile(filePath: string, stableMs: number, checkMs: number): Promise<boolean> {
  let stableFor = 0;
  let lastSize = -1;

  while (stableFor < stableMs) {
    const stats = await stat(filePath).catch(() => null);
    if (!stats || !stats.isFile()) return false;
    if (stats.size > 0 && stats.size === lastSize) {
      stableFor += checkMs;
    } else {
      stableFor = 0;
      lastSize = stats.size;
    }
    await delay(checkMs);
  }

  return true;
}

async function runPrepare(agentRoot: string, filePath: string): Promise<number> {
  return await new Promise((resolveRun) => {
    const child = spawn('bun', ['run', 'ingest:prepare', '--', filePath], {
      cwd: agentRoot,
      stdio: 'inherit',
    });
    child.on('close', (code) => resolveRun(code ?? 1));
  });
}

async function ensureDir(path: string): Promise<void> {
  await mkdir(path, { recursive: true });
}

async function handleFile(cfg: WatchConfig, filePath: string): Promise<void> {
  if (!isImageFile(filePath)) return;
  if (!existsSync(filePath)) return;

  const marker = markerPath(cfg.markerDir, filePath);
  if (existsSync(marker)) return;

  const stable = await waitForStableFile(filePath, cfg.stableMs, cfg.checkMs);
  if (!stable) return;

  const exitCode = await runPrepare(cfg.agentRoot, filePath);
  if (exitCode !== 0) {
    console.error(`prepare failed for ${filePath} (code=${exitCode})`);
    return;
  }

  await ensureDir(cfg.markerDir);
  await writeFile(
    marker,
    JSON.stringify({ file: filePath, prepared_at: new Date().toISOString() }, null, 2),
    'utf8'
  );
}

async function main(): Promise<void> {
  const root = repoRoot();
  await loadRootEnv(root);
  const cfg = parseArgs(process.argv.slice(2), root);
  const incomingPrefix = cfg.incomingDir.endsWith(sep) ? cfg.incomingDir : `${cfg.incomingDir}${sep}`;

  await ensureDir(cfg.incomingDir);
  await ensureDir(cfg.markerDir);

  console.log(`Watching ${cfg.incomingDir} for new poster images...`);

  const pending = new Set<string>();
  const queue: string[] = [];
  let processing = false;

  const enqueue = (filePath: string) => {
    if (pending.has(filePath)) return;
    pending.add(filePath);
    queue.push(filePath);
    if (!processing) void processQueue();
  };

  const processQueue = async () => {
    if (processing) return;
    processing = true;
    while (queue.length > 0) {
      const next = queue.shift();
      if (!next) continue;
      pending.delete(next);
      await handleFile(cfg, next);
    }
    processing = false;
  };

  const watcher = watch(cfg.incomingDir, { persistent: true }, (_event, filename) => {
    if (!filename) return;
    const filePath = resolve(cfg.incomingDir, filename.toString());
    if (!filePath.startsWith(incomingPrefix)) return;
    enqueue(filePath);
  });

  process.on('SIGINT', () => {
    watcher.close();
    process.exit(0);
  });
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
