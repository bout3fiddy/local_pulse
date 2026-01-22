import { execSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { join } from 'node:path';

import { loadConfig } from './config.js';
import { ensureDir, writeJson } from './lib/files.js';
import { makeClaudeModel } from './lib/llm.js';
import { gatewayApplyPacket, gatewayCreatePoster, gatewayMoondreamExtract, gatewayScrapeUrl, gatewayValidatePulse } from './tools/gateway.js';
import { runVisionNormalizer } from './subagents/vision.js';
import { selectEventPage } from './subagents/event_page.js';
import { resolveVenue } from './subagents/venue.js';
import { enrichEntities } from './subagents/entities.js';
import { compilePulseScript } from './subagents/compiler.js';
import { fixPulseScript } from './subagents/fix_pulse.js';

function repoRoot(): string {
  if (process.env.REPO_ROOT && process.env.REPO_ROOT.trim().length > 0) return process.env.REPO_ROOT.trim();
  return execSync('git rev-parse --show-toplevel', { encoding: 'utf8' }).trim();
}

function uniq<T>(arr: T[]): T[] {
  const seen = new Set<string>();
  const out: T[] = [];
  for (const a of arr) {
    const k = JSON.stringify(a);
    if (seen.has(k)) continue;
    seen.add(k);
    out.push(a);
  }
  return out;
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

function pickSignals(vision: any, moondream: any) {
  const firstEvent = Array.isArray(vision?.events) ? vision.events[0] : undefined;
  const answers = moondream?.answers ?? {};
  const eventTitle = firstEvent?.title || answers?.title || undefined;
  const venueName = firstEvent?.location || answers?.venue || undefined;
  const cityHint =
    typeof answers?.venue === 'string' && answers.venue.includes(',')
      ? answers.venue.split(',').slice(-1)[0].trim()
      : undefined;
  const city = cityHint || undefined;
  let performers = (firstEvent?.performers || []).map((x: any) => (typeof x === 'string' ? x : x?.name)).filter(Boolean);
  if (performers.length === 0 && typeof answers?.lineup === 'string') {
    performers = answers.lineup
      .split(/,|\n/)
      .map((p: string) => p.trim())
      .filter(Boolean);
  }
  const dateHints: string[] = [];
  if (firstEvent?.datetime) dateHints.push(String(firstEvent.datetime));
  if (answers?.date_time) dateHints.push(String(answers.date_time));
  return { eventTitle, venueName, city, performers, dateHints };
}

function parseArgs(argv: string[]): { imagePath: string | null; adminEmail?: string } {
  let imagePath: string | null = null;
  let adminEmail: string | undefined;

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
    if (!arg.startsWith('-') && !imagePath) {
      imagePath = arg;
    }
  }

  return { imagePath, adminEmail };
}

async function main() {
  const { imagePath, adminEmail } = parseArgs(process.argv.slice(2));
  if (!imagePath) {
    console.error('Usage: bun run ingest -- <image.jpg> [--admin-email you@example.com]');
    process.exit(2);
  }

  if (adminEmail) {
    process.env.ADMIN_EMAIL = adminEmail;
  }

  const cfg = loadConfig();
  const model = makeClaudeModel(cfg.claudeModel);

  const root = repoRoot();
  const runRoot = join(root, cfg.runDirRoot);
  await ensureDir(runRoot);

  // STEP 1: Create poster row + store image (deterministic)
  const created = await gatewayCreatePoster({
    imagePath,
    uploadedBy: cfg.adminEmail,
    publish: false,
    forceNew: process.env.FORCE_NEW === '1'
  });

  const posterId = created.poster_id ?? created.existing_poster_id;
  const runId = randomUUID();
  const runDir = join(runRoot, posterId, runId);
  await ensureDir(runDir);

  await writeJson(join(runDir, '00_create_poster.json'), created);

  if (created.duplicate && !process.env.FORCE_NEW) {
    console.log(
      JSON.stringify(
        {
          status: 'duplicate',
          poster_id: created.existing_poster_id,
          similarity: created.similarity,
          message: 'Duplicate detected; set FORCE_NEW=1 to ingest anyway.'
        },
        null,
        2
      )
    );
    return;
  }

  // STEP 2: Local vision/OCR with Moondream Station
  const moondream = await gatewayMoondreamExtract({ imagePath, endpoint: cfg.moondreamEndpoint });
  await writeJson(join(runDir, '01_moondream.json'), moondream);

  // STEP 3: Quick scrape of website URL (if any)
  const qrUrl: string | null = created.qr_url ?? null;
  let qrScrape: any | null = null;
  if (qrUrl) {
    try {
      qrScrape = await gatewayScrapeUrl({ url: qrUrl });
      await writeJson(join(runDir, '02_qr_scrape.json'), qrScrape);
    } catch (e: any) {
      await writeJson(join(runDir, '02_qr_scrape_error.json'), { error: String(e) });
    }
  }

  // STEP 4: Normalize vision output into the expected JSON shape
  const vision = await runVisionNormalizer({
    model,
    inputs: {
      moondream,
      qrUrl,
      scrapedSummaries: qrScrape?.excerpt ? [{ url: qrUrl, excerpt: qrScrape.excerpt }] : []
    }
  });
  await writeJson(join(runDir, '03_vision_normalized.json'), vision);

  // STEP 5: Persist vision/events/entities early (so poster becomes editable as owner)
  const firstApplyPacket = {
    poster_id: posterId,
    actor_email: cfg.adminEmail,
    run_id: runId,
    mode: 'merge',
    vision: {
      vision_model: 'moondream+claude',
      vision_result: vision,
      processing_time: 0.0,
      is_safe: vision.moderation?.is_safe ?? true,
      rejection_reason: vision.moderation?.rejection_reason,
      rejection_details: vision.moderation?.rejection_details
    },
    events: vision.events ?? [],
    entities: vision.entities ?? [],
    notes: 'agentic-gateway: initial vision normalization'
  };
  await writeJson(join(runDir, '04_apply_packet_initial.json'), firstApplyPacket);
  const firstApplyRes = await gatewayApplyPacket({ packet: firstApplyPacket, runDir });
  await writeJson(join(runDir, '05_apply_result_initial.json'), firstApplyRes);

  // STEP 6: Build candidate URLs for event page selection
  const detectedUrls: string[] = Array.isArray(moondream?.urls) ? moondream.urls : [];
  const candidateUrls = uniqUrls([
    qrUrl,
    ...detectedUrls,
    ...(qrScrape?.extraction?.ticket_urls ?? [])
  ]).slice(0, cfg.maxCandidateUrls);

  // Optional search expansion via Tavily
  let tavilyUrls: string[] = [];
  if (cfg.tavilyApiKey) {
    const signals = pickSignals(vision, moondream);
    const q = `${signals.eventTitle ?? ''} ${signals.venueName ?? ''} ${signals.city ?? ''} tickets`.trim();
    try {
      const { tavilySearch } = await import('./tools/tavily.js');
      const r = await tavilySearch(cfg.tavilyApiKey, q, { maxResults: 8, searchDepth: 'advanced', timeoutMs: 12_000 });
      tavilyUrls = (r.results ?? []).map((x: any) => x.url).filter(Boolean);
      await writeJson(join(runDir, '06_tavily_event_search.json'), { query: q, response: r });
    } catch (e: any) {
      await writeJson(join(runDir, '06_tavily_event_search_error.json'), { error: String(e) });
    }
  }

  const allUrls = uniqUrls([...candidateUrls, ...tavilyUrls]).slice(0, cfg.maxScrapeUrls);

  // STEP 7: Scrape candidate pages deterministically
  const scrapedPages: any[] = [];
  for (let i = 0; i < allUrls.length; i += 1) {
    const u = allUrls[i];
    const idx = String(i + 1).padStart(2, '0');
    try {
      const s = await gatewayScrapeUrl({ url: u });
      scrapedPages.push(s);
      await writeJson(join(runDir, `07_scrape_${idx}.json`), s);
    } catch (e: any) {
      await writeJson(join(runDir, `07_scrape_error_${idx}.json`), { url: u, error: String(e) });
    }
  }

  // STEP 8: Select canonical event page + ticketing
  const signals = pickSignals(vision, moondream);
  const selection = await selectEventPage({
    model,
    candidates: scrapedPages.map((p) => ({ url: p.url, excerpt: p.excerpt, extraction: p.extraction })),
    signals
  });
  await writeJson(join(runDir, '08_event_page_selection.json'), selection);

  // STEP 9: Resolve venue (prefer Places API)
  const venueData = await resolveVenue({
    googlePlacesApiKey: cfg.googlePlacesApiKey,
    venueName: signals.venueName,
    city: signals.city
  });
  await writeJson(join(runDir, '09_venue.json'), venueData);

  // STEP 10: Enrich entities
  const enrichedEntities = await enrichEntities({
    model,
    baseEntities: vision.entities ?? [],
    tavilyApiKey: cfg.tavilyApiKey,
    localeHint: signals.city ?? undefined,
    maxEntities: 12
  });
  await writeJson(join(runDir, '10_enriched_entities.json'), enrichedEntities);

  // STEP 11: Compile pulse script
  const contextForCompiler = {
    poster_id: posterId,
    qr_url: qrUrl,
    event_page_selection: selection,
    venue_data: venueData,
    vision,
    moondream,
    enriched_entities: enrichedEntities,
    scraped_pages: scrapedPages.map((p) => ({ url: p.url, excerpt: p.excerpt, extraction: p.extraction }))
  };

  let pulse = await compilePulseScript({ model, context: contextForCompiler });
  await writeJson(join(runDir, '11_pulse_raw.json'), { pulse });

  // STEP 12: Validate + repair loop (max 2 fixes)
  const region = inferRegion(venueData?.address ?? null, signals.city ?? null);

  let validation = await gatewayValidatePulse({ script: pulse, region, runDir });
  await writeJson(join(runDir, '12_validate_0.json'), validation);

  for (let i = 0; i < 2 && !validation.valid; i++) {
    pulse = await fixPulseScript({
      model,
      currentScript: pulse,
      validationErrors: validation.errors ?? [],
      context: contextForCompiler
    });
    await writeJson(join(runDir, `11_pulse_fixed_${i + 1}.json`), { pulse });
    validation = await gatewayValidatePulse({ script: pulse, region, runDir });
    await writeJson(join(runDir, `12_validate_${i + 1}.json`), validation);
  }

  // STEP 13: Final DB apply
  const finalPacket = {
    poster_id: posterId,
    actor_email: cfg.adminEmail,
    run_id: runId,
    mode: 'overwrite',
    poster: {
      uploaded_by: cfg.adminEmail,
      region,
      venue_data: venueData,
      website_url: selection.event_page_url ?? qrUrl,
      website_source: selection.event_page_url ? 'agentic:event_page' : qrUrl ? 'qr' : undefined,
      ticketing_url: selection.ticketing_url ?? undefined,
      user_provided_urls: uniqUrls([
        qrUrl,
        selection.event_page_url,
        selection.ticketing_url,
        ...(detectedUrls ?? []),
        ...(selection.supporting_urls ?? [])
      ])
    },
    entities: enrichedEntities,
    compiled: {
      compiled_pulse_script: pulse,
      search_blob: validation.search_blob ?? undefined,
      published: false
    },
    notes: 'agentic-gateway: final compilation'
  };
  await writeJson(join(runDir, '13_apply_packet_final.json'), finalPacket);
  const finalApply = await gatewayApplyPacket({ packet: finalPacket, runDir });
  await writeJson(join(runDir, '14_apply_result_final.json'), finalApply);

  console.log(
    JSON.stringify(
      {
        status: validation.valid ? 'ok' : 'needs_review',
        poster_id: posterId,
        region,
        event_page_url: selection.event_page_url ?? null,
        ticketing_url: selection.ticketing_url ?? null,
        published: false,
        validation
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
