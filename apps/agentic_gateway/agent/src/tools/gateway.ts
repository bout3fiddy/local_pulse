import { execSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { execJson } from '../lib/exec.js';
import { writeJson } from '../lib/files.js';

function repoRoot(): string {
  if (process.env.REPO_ROOT && process.env.REPO_ROOT.trim().length > 0) return process.env.REPO_ROOT.trim();
  try {
    return execSync('git rev-parse --show-toplevel', { encoding: 'utf8' }).trim();
  } catch {
    return process.cwd();
  }
}

const ROOT = repoRoot();
const PY = process.env.AGENTIC_GATEWAY_PY ?? process.env.PYTHON ?? 'python3';
const PY_MODULE = 'apps.agentic_gateway.cli';

async function execGateway(cmd: string[], opts: { timeoutMs?: number } = {}): Promise<any> {
  return await execJson(cmd, { timeoutMs: opts.timeoutMs, cwd: ROOT, env: { PYTHONPATH: ROOT } });
}

export async function gatewayCreatePoster(opts: {
  imagePath: string;
  uploadedBy: string;
  publish?: boolean;
  forceNew?: boolean;
  databaseUrl?: string;
}): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'create-poster', '--image', opts.imagePath, '--uploaded-by', opts.uploadedBy];
  if (opts.publish) cmd.push('--published');
  if (opts.forceNew) cmd.push('--force-new');
  if (opts.databaseUrl) cmd.push('--database-url', opts.databaseUrl);
  return await execGateway(cmd);
}

export async function gatewayScrapeUrl(opts: { url: string }): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'scrape-url', '--url', opts.url];
  return await execGateway(cmd, { timeoutMs: 120_000 });
}

export async function gatewayMoondreamExtract(opts: { imagePath: string; endpoint?: string }): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'moondream-extract', '--image', opts.imagePath];
  if (opts.endpoint) cmd.push('--endpoint', opts.endpoint);
  return await execGateway(cmd, { timeoutMs: 120_000 });
}

export async function gatewayValidatePulse(opts: { script: string; region?: string; runDir?: string }): Promise<any> {
  const runDir = opts.runDir ?? tmpdir();
  const scriptPath = join(runDir, `agentic_pulse_${randomUUID()}.md`);
  await writeFile(scriptPath, opts.script, 'utf8');

  const cmd: string[] = [PY, '-m', PY_MODULE, 'validate-pulse', '--script-file', scriptPath];
  if (opts.region) cmd.push('--region', opts.region);
  return await execGateway(cmd);
}

export async function gatewayApplyPacket(opts: {
  packet: any;
  databaseUrl?: string;
  runDir?: string;
}): Promise<any> {
  const runDir = opts.runDir ?? tmpdir();
  const packetPath = join(runDir, `agentic_packet_${randomUUID()}.json`);
  await writeJson(packetPath, opts.packet);

  const cmd: string[] = [PY, '-m', PY_MODULE, 'apply', '--packet', packetPath];
  if (opts.databaseUrl) cmd.push('--database-url', opts.databaseUrl);
  return await execGateway(cmd);
}

export async function gatewayGetBundle(opts: { posterId: string; databaseUrl?: string }): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'get-bundle', '--poster-id', opts.posterId];
  if (opts.databaseUrl) cmd.push('--database-url', opts.databaseUrl);
  return await execGateway(cmd);
}
