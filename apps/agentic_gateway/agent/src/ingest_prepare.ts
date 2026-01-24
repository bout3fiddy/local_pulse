import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { loadConfig } from './config.js';
import { ensureDir, readJson, writeJson } from './lib/files.js';
import { gatewayValidatePulse } from './tools/gateway.js';

const ENTITY_TYPES_LIST = ['musical_performer', 'visual_artist', 'venue', 'organization', 'event'].join(', ');
const EXISTING_TYPES_STR = 'music, art, activism, educational, general';

function repoRoot(): string {
  if (process.env.REPO_ROOT && process.env.REPO_ROOT.trim().length > 0) return process.env.REPO_ROOT.trim();
  return resolve(fileURLToPath(new URL('../../../../', import.meta.url)));
}

function uniqUrls(urls: Array<string | null | undefined>): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const u of urls) {
    const s = (u ?? '').trim();
    if (!s) continue;
    const key = s.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(s);
  }
  return out;
}

const KNOWN_REGION_CITIES = [
  'Amsterdam',
  'Rotterdam',
  'Utrecht',
  'Den Haag',
  'Haarlem',
  'Groningen',
  'Maastricht',
  'Eindhoven',
  'Nijmegen',
  'Tilburg'
];

function inferRegion(venueAddress?: string | null, cityHint?: string | null): string {
  const hay = `${venueAddress ?? ''} ${cityHint ?? ''}`.toLowerCase();
  for (const r of KNOWN_REGION_CITIES) {
    if (hay.includes(r.toLowerCase())) return 'NL';
  }
  return process.env.DEFAULT_REGION?.trim() || 'unknown';
}

function pickSignals(vision: any) {
  const firstEvent = Array.isArray(vision?.events) ? vision.events[0] : undefined;
  const eventTitle = firstEvent?.title || firstEvent?.name || undefined;
  const venueName = firstEvent?.location || firstEvent?.venue || undefined;
  const cityHint =
    typeof venueName === 'string' && venueName.includes(',')
      ? venueName.split(',').slice(-1)[0].trim()
      : undefined;
  const city = cityHint || undefined;
  let performers = (firstEvent?.performers || []).map((x: any) => (typeof x === 'string' ? x : x?.name)).filter(Boolean);
  if (performers.length === 0 && Array.isArray(vision?.entities)) {
    performers = vision.entities
      .filter((e: any) => ['musical_performer', 'visual_artist'].includes(String(e?.entity_type)))
      .map((e: any) => e?.name)
      .filter(Boolean);
  }
  const dateHints: string[] = [];
  if (firstEvent?.datetime) dateHints.push(String(firstEvent.datetime));
  if (Array.isArray(firstEvent?.datetimes)) dateHints.push(...firstEvent.datetimes.map((d: any) => String(d)));
  return { eventTitle, venueName, city, performers, dateHints };
}

function extractUrlsFromText(text?: string | null): string[] {
  if (!text) return [];
  const matches = text.match(/https?:\/\/[^\s)\]}>'\"]+/gi) ?? [];
  return matches.map((u) => u.replace(/[.,;:)\]}>'\"\n\r\t]+$/g, ''));
}

function parseArgs(argv: string[]): { imagePath: string | null; adminEmail?: string; runId?: string } {
  let imagePath: string | null = null;
  let adminEmail: string | undefined;
  let runId: string | undefined;

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--image' && argv[i + 1]) {
      imagePath = argv[i + 1];
      i += 1;
      continue;
    }
    if (arg === '--admin-email' && argv[i + 1]) {
      adminEmail = argv[i + 1];
      i += 1;
      continue;
    }
    if ((arg === '--run-id' || arg === '--run') && argv[i + 1]) {
      runId = argv[i + 1];
      i += 1;
      continue;
    }
    if (!arg.startsWith('-') && !imagePath) {
      imagePath = arg;
    }
  }

  return { imagePath, adminEmail, runId };
}

function buildQualityReport(opts: {
  runId: string;
  imagePath: string;
  vision: any;
  validation: any;
  selection: any;
  venueData: any;
  region: string;
}) {
  const missing: string[] = [];
  const warnings: string[] = [];

  if (!opts.vision?.poster_text) missing.push('poster_text');
  if (!Array.isArray(opts.vision?.events) || opts.vision.events.length === 0) missing.push('events');
  if (!Array.isArray(opts.vision?.entities) || opts.vision.entities.length === 0) missing.push('entities');

  if (!opts.selection?.event_page_url) missing.push('event_page_url');
  if (!opts.selection?.ticketing_url) missing.push('ticketing_url');

  const hasVenue = !!(opts.venueData?.place_id || opts.venueData?.address || opts.venueData?.name);
  if (!hasVenue) missing.push('venue_data');

  if (!opts.validation?.valid) missing.push('pulse_validation');
  if (!opts.validation?.search_blob) missing.push('search_blob');

  if (opts.vision?.moderation?.is_safe === false) missing.push('moderation_reject');
  if (typeof opts.selection?.confidence === 'number' && opts.selection.confidence < 0.7) {
    warnings.push(`event_page_confidence_low:${opts.selection.confidence}`);
  }

  const recommendation = missing.includes('moderation_reject') ? 'reject' : missing.length > 0 ? 'review' : 'approve';

  return {
    run_id: opts.runId,
    image_path: opts.imagePath,
    created_at: new Date().toISOString(),
    region: opts.region,
    moderation: opts.vision?.moderation ?? { is_safe: true },
    validation: {
      valid: opts.validation?.valid ?? false,
      errors: opts.validation?.errors ?? [],
      search_blob: opts.validation?.search_blob ?? null
    },
    selection: {
      event_page_url: opts.selection?.event_page_url ?? null,
      ticketing_url: opts.selection?.ticketing_url ?? null,
      confidence: opts.selection?.confidence ?? null
    },
    venue_data: opts.venueData ?? null,
    missing_fields: missing,
    warnings,
    recommendation
  };
}

async function runCodex(opts: {
  prompt: string;
  imagePath: string;
  repoRoot: string;
  runDir: string;
}): Promise<void> {
  await new Promise<void>((resolve, reject) => {
    const model = (process.env.CODEX_MODEL ?? 'gpt-5.2').trim();
    const reasoningEffort = (process.env.CODEX_REASONING_EFFORT ?? 'low').trim();
    const args = [
      'exec',
      '--cd',
      opts.repoRoot,
      '--color',
      'never',
      ...(model ? ['--model', model] : []),
      ...(reasoningEffort ? ['--config', `model_reasoning_effort="${reasoningEffort}"`] : []),
      '--image',
      opts.imagePath,
      '--output-last-message',
      join(opts.runDir, 'codex_last_message.txt'),
      '--full-auto',
      '-'
    ];

    const env = {
      ...process.env,
      DATABASE_URL: '',
      DATABASE_URL_PROD: '',
      PROD_DATABASE_URL: ''
    };

    const child = spawn('codex', args, { stdio: ['pipe', 'inherit', 'inherit'], env });
    child.stdin.write(opts.prompt);
    child.stdin.end();

    child.on('error', (err) => reject(err));
    child.on('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`codex exec failed with code ${code ?? 'unknown'}`));
    });
  });
}

async function readJsonIfExists(path: string): Promise<any | null> {
  try {
    return await readJson(path);
  } catch {
    return null;
  }
}

async function main() {
  const { imagePath, adminEmail, runId: runIdArg } = parseArgs(process.argv.slice(2));
  if (!imagePath) {
    console.error('Usage: bun run ingest:prepare -- <image.jpg> [--admin-email you@example.com]');
    process.exit(2);
  }

  if (adminEmail) {
    process.env.ADMIN_EMAIL = adminEmail;
  }

  const cfg = loadConfig();
  const root = repoRoot();
  const runRoot = join(root, cfg.runDirRoot);
  await ensureDir(runRoot);

  const runId = runIdArg || randomUUID();
  const runDir = join(runRoot, runId);
  await ensureDir(runDir);

  await writeJson(join(runDir, '00_prepare_meta.json'), {
    run_id: runId,
    image_path: imagePath,
    created_at: new Date().toISOString()
  });

  const promptPath = join(root, 'apps', 'agentic_gateway', 'agent', 'prompts', 'codex_prepare.md');
  const promptTemplate = await readFile(promptPath, 'utf8');
  const currentDate = new Date().toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: '2-digit',
    year: 'numeric'
  });

  const prompt = promptTemplate
    .replaceAll('{{RUN_ID}}', runId)
    .replaceAll('{{RUN_DIR}}', runDir)
    .replaceAll('{{IMAGE_PATH}}', imagePath)
    .replaceAll('{{REPO_ROOT}}', root)
    .replaceAll('{{CURRENT_DATE}}', currentDate)
    .replaceAll('{{ENTITY_TYPES_LIST}}', ENTITY_TYPES_LIST)
    .replaceAll('{{EXISTING_TYPES_STR}}', EXISTING_TYPES_STR);

  await writeFile(join(runDir, 'codex_prompt.md'), prompt, 'utf8');

  await runCodex({ prompt, imagePath, repoRoot: root, runDir });

  const visionPath = join(runDir, '01_vision_normalized.json');
  const selectionPath = join(runDir, '04_event_page_selection.json');
  const compiledPath = join(runDir, '08_compiled_pulse_script.md');

  const vision = await readJson(visionPath);
  const selection = await readJson(selectionPath);
  const venueData = await readJsonIfExists(join(runDir, '05_venue.json'));
  const enrichedEntities = (await readJsonIfExists(join(runDir, '06_enriched_entities.json'))) ?? [];
  const compiledScript = (await readFile(compiledPath, 'utf8')).trim();

  if (!compiledScript) {
    throw new Error('compiled pulse script is empty; check codex output');
  }

  const signals = pickSignals(vision);
  const region = inferRegion(venueData?.address ?? null, signals.city ?? null);

  const validation = await gatewayValidatePulse({ script: compiledScript, region, runDir });
  await writeJson(join(runDir, '09_validation.json'), validation);

  const detectedUrls = uniqUrls([
    vision?.website?.url,
    ...(vision?.website?.other_urls ?? []),
    ...extractUrlsFromText(vision?.poster_text)
  ]);

  const packet = {
    poster_id: '__PENDING__',
    actor_email: cfg.adminEmail,
    run_id: runId,
    mode: 'overwrite',
    poster: {
      uploaded_by: cfg.adminEmail,
      region,
      venue_data: venueData ?? undefined,
      website_url: selection?.event_page_url ?? undefined,
      website_source: selection?.event_page_url ? 'agentic:event_page' : undefined,
      ticketing_url: selection?.ticketing_url ?? undefined,
      user_provided_urls: uniqUrls([
        selection?.event_page_url,
        selection?.ticketing_url,
        ...(detectedUrls ?? []),
        ...(selection?.supporting_urls ?? [])
      ])
    },
    entities: enrichedEntities,
    compiled: {
      compiled_pulse_script: compiledScript,
      search_blob: validation.search_blob ?? undefined,
      published: false
    },
    notes: 'agentic-gateway: codex prepare run (awaiting approval)'
  };

  await writeJson(join(runDir, 'agentic_packet.json'), packet);

  const qualityReport = buildQualityReport({
    runId,
    imagePath,
    vision,
    validation,
    selection,
    venueData,
    region
  });

  await writeJson(join(runDir, 'quality_report.json'), qualityReport);

  console.log(
    JSON.stringify(
      {
        status: 'prepared',
        run_id: runId,
        recommendation: qualityReport.recommendation,
        missing_fields: qualityReport.missing_fields,
        warnings: qualityReport.warnings,
        event_page_url: selection?.event_page_url ?? null,
        ticketing_url: selection?.ticketing_url ?? null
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
