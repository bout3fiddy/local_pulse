import { randomUUID } from 'node:crypto';
import { writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { execJson } from '../lib/exec.js';
import { writeJson } from '../lib/files.js';
import { repoRoot } from '../lib/repo_root.js';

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
  userProvidedUrls?: string[];
  locationHint?: string;
  venuePlaceId?: string;
  extraContext?: string;
  ticketingUrl?: string;
  visionModel?: string;
}): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'create-poster', '--image', opts.imagePath, '--uploaded-by', opts.uploadedBy];
  if (opts.publish) cmd.push('--published');
  if (opts.forceNew) cmd.push('--force-new');
  if (opts.userProvidedUrls && opts.userProvidedUrls.length > 0) {
    const urlsPath = join(tmpdir(), `agentic_user_urls_${randomUUID()}.json`);
    await writeJson(urlsPath, opts.userProvidedUrls);
    cmd.push('--user-urls', urlsPath);
  }
  if (opts.locationHint) cmd.push('--location-hint', opts.locationHint);
  if (opts.venuePlaceId) cmd.push('--venue-place-id', opts.venuePlaceId);
  if (opts.extraContext) cmd.push('--extra-context', opts.extraContext);
  if (opts.ticketingUrl) cmd.push('--ticketing-url', opts.ticketingUrl);
  if (opts.visionModel) cmd.push('--vision-model', opts.visionModel);
  if (opts.databaseUrl) cmd.push('--database-url', opts.databaseUrl);
  return await execGateway(cmd);
}

export async function gatewayScrapeWebsites(opts: {
  urls: string[];
  posterText?: string;
  posterId?: string;
  runId?: string;
  stage?: string;
}): Promise<any> {
  const tmpPath = join(tmpdir(), `agentic_urls_${randomUUID()}.json`);
  await writeJson(tmpPath, opts.urls);
  const cmd: string[] = [PY, '-m', PY_MODULE, 'scrape-websites', '--urls', tmpPath];
  if (opts.posterText) cmd.push('--poster-text', opts.posterText);
  if (opts.posterId) cmd.push('--poster-id', opts.posterId);
  if (opts.runId) cmd.push('--run-id', opts.runId);
  if (opts.stage) cmd.push('--stage', opts.stage);
  return await execGateway(cmd, { timeoutMs: 180_000 });
}

export async function gatewayValidatePulse(opts: { script: string; region?: string; runDir?: string }): Promise<any> {
  const runDir = opts.runDir ?? tmpdir();
  const scriptPath = join(runDir, `agentic_pulse_${randomUUID()}.md`);
  await writeFile(scriptPath, opts.script, 'utf8');

  const cmd: string[] = [PY, '-m', PY_MODULE, 'validate-pulse', '--script-file', scriptPath];
  if (opts.region) cmd.push('--region', opts.region);
  return await execGateway(cmd);
}

export async function gatewayBuildContext(opts: { input: any; runDir?: string }): Promise<any> {
  const runDir = opts.runDir ?? tmpdir();
  const inputPath = join(runDir, `agentic_context_${randomUUID()}.json`);
  await writeJson(inputPath, opts.input);
  const cmd: string[] = [PY, '-m', PY_MODULE, 'build-context', '--input', inputPath];
  return await execGateway(cmd);
}

export async function gatewayUpdateContext(opts: {
  context: string;
  enrichedEntities: any[];
  runDir?: string;
}): Promise<any> {
  const runDir = opts.runDir ?? tmpdir();
  const contextPath = join(runDir, `agentic_context_${randomUUID()}.md`);
  const entitiesPath = join(runDir, `agentic_entities_${randomUUID()}.json`);
  await writeFile(contextPath, opts.context, 'utf8');
  await writeJson(entitiesPath, opts.enrichedEntities);

  const cmd: string[] = [PY, '-m', PY_MODULE, 'update-context', '--context-file', contextPath, '--entities', entitiesPath];
  return await execGateway(cmd);
}

export async function gatewayEnrichEntities(opts: {
  visionPath: string;
  urlsPath?: string;
  region?: string;
  locationHint?: string;
  maxEntities?: number;
  providers?: string;
  runId?: string;
  outPath?: string;
  useDbCache?: boolean;
  databaseUrl?: string;
}): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'enrich-entities', '--vision', opts.visionPath];
  if (opts.urlsPath) cmd.push('--urls', opts.urlsPath);
  if (opts.region) cmd.push('--region', opts.region);
  if (opts.locationHint) cmd.push('--location-hint', opts.locationHint);
  if (opts.maxEntities) cmd.push('--max-entities', String(opts.maxEntities));
  if (opts.providers) cmd.push('--providers', opts.providers);
  if (opts.runId) cmd.push('--run-id', opts.runId);
  if (opts.outPath) cmd.push('--out', opts.outPath);
  if (opts.useDbCache) cmd.push('--use-db-cache');
  if (opts.databaseUrl) cmd.push('--database-url', opts.databaseUrl);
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

export async function gatewayEventTypes(opts: { databaseUrl?: string }): Promise<any> {
  const cmd: string[] = [PY, '-m', PY_MODULE, 'event-types'];
  if (opts.databaseUrl) cmd.push('--database-url', opts.databaseUrl);
  return await execGateway(cmd);
}
