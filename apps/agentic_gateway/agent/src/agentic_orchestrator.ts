import { randomUUID } from 'node:crypto';
import { mkdir, readFile, rename } from 'node:fs/promises';
import { extname, join } from 'node:path';

import { z } from 'zod';

import { loadConfig } from './config.js';
import { writeJson } from './lib/files.js';
import { repoRoot } from './lib/repo_root.js';
import {
  createGeminiClient,
  generateJsonWithImage,
  generateText
} from './lib/gemini.js';
import { cleanPulseScript, dedupeHeadlinerSpotify, extractHeadlinerSpotifyUrl } from './lib/pulse_postprocess.js';
import { buildVisionPrompt } from './lib/vision_prompt.js';
import { loadCompilerPrompt } from './lib/prompts.js';
import { VisionNormalizedSchema } from './schemas/vision.js';
import {
  gatewayApplyPacket,
  gatewayBuildContext,
  gatewayCreatePoster,
  gatewayEnrichEntities,
  gatewayEventTypes,
  gatewayScrapeWebsites,
  gatewayUpdateContext,
  gatewayValidatePulse
} from './tools/gateway.js';

export type RunMode = 'apply' | 'prepare';

export type RunState = {
  runId: string;
  imagePath: string;
  mode: RunMode;
  posterId?: string | null;
  created?: any;
  scrape?: any;
  vision?: z.infer<typeof VisionNormalizedSchema> | null;
  contextDoc?: string | null;
  enrichedEntities?: any[] | null;
  updatedContextDoc?: string | null;
  compiledScript?: string | null;
  validation?: any;
  packet?: any;
  applyResult?: any;
  userProvidedUrls?: string[];
  locationHint?: string | null;
  extraContext?: string | null;
  ticketingUrl?: string | null;
  venuePlaceId?: string | null;
};

const MAX_AGENT_STEPS = Number(process.env.AGENTIC_MAX_STEPS || 18);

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

function extractUrlsFromText(text?: string | null): string[] {
  if (!text) return [];
  const matches = text.match(/https?:\/\/[^\s)\]}>'\"]+/gi) ?? [];
  return matches.map((u) => u.replace(/[.,;:)\]}>'\"\n\r\t]+$/g, ''));
}

function inferRegion(defaultRegion: string): string {
  return defaultRegion || 'unknown';
}

function mimeTypeFromPath(path: string): string {
  const ext = extname(path).toLowerCase();
  if (ext === '.png') return 'image/png';
  if (ext === '.webp') return 'image/webp';
  if (ext === '.gif') return 'image/gif';
  if (ext === '.tif' || ext === '.tiff') return 'image/tiff';
  if (ext === '.heic') return 'image/heic';
  if (ext === '.heif') return 'image/heif';
  return 'image/jpeg';
}

function parseArgs(value: any): any {
  if (value == null) return {};
  if (typeof value === 'string') {
    try {
      return JSON.parse(value);
    } catch {
      return {};
    }
  }
  return value;
}

function coerceStringList(value: any): string[] | undefined {
  if (value == null) return undefined;
  if (Array.isArray(value)) {
    const items = value.map((item) => String(item ?? '').trim()).filter(Boolean);
    return items.length > 0 ? items : undefined;
  }
  if (typeof value === 'string') {
    const trimmed = value.trim();
    if (!trimmed) return undefined;
    try {
      const parsed = JSON.parse(trimmed);
      if (Array.isArray(parsed)) {
        const items = parsed.map((item) => String(item ?? '').trim()).filter(Boolean);
        return items.length > 0 ? items : undefined;
      }
    } catch {
      // fall through to comma parsing
    }
    const items = trimmed.split(',').map((part) => part.trim()).filter(Boolean);
    return items.length > 0 ? items : undefined;
  }
  return undefined;
}

function extractOutputs(interaction: any): any[] {
  return interaction.outputs ?? interaction.output ?? [];
}

type FunctionCall = { id?: string; name: string; args: any };

function extractFunctionCalls(outputs: any[]): FunctionCall[] {
  const calls: FunctionCall[] = [];
  for (const output of outputs) {
    if (output?.type === 'function_call' && output?.name) {
      const args = parseArgs(output.arguments ?? {});
      calls.push({ id: output.id, name: output.name, args });
      continue;
    }

    const call =
      output?.functionCall ||
      output?.function_call ||
      output?.functionCallData ||
      output?.function_call_data ||
      output?.function_call?.function ||
      output?.functionCall?.function;

    if (output?.type === 'function_call' && output?.function_call) {
      const args = parseArgs(output.function_call.arguments ?? output.function_call.args ?? {});
      calls.push({ id: output.function_call.id, name: output.function_call.name, args });
      continue;
    }

    if (output?.type === 'function_call' && output?.functionCall) {
      const args = parseArgs(output.functionCall.arguments ?? output.functionCall.args ?? {});
      calls.push({ id: output.functionCall.id, name: output.functionCall.name, args });
      continue;
    }

    if (call && call.name) {
      const args = parseArgs(call.arguments ?? call.args ?? {});
      calls.push({ id: call.id, name: call.name, args });
    }
  }
  return calls;
}

function extractOutputText(outputs: any[]): string {
  for (const output of outputs) {
    if (output?.type === 'text' && output?.text) return String(output.text);
    if (output?.type === 'output_text' && output?.text) return String(output.text);
    if (output?.output_text) return String(output.output_text);
    if (output?.content?.text) return String(output.content.text);
  }
  return '';
}

function buildToolDeclarations() {
  return [
    {
      type: 'function',
      name: 'create_poster',
      description: 'Create poster row and store image.',
      parameters: {
        type: 'object',
        properties: {
          image_path: { type: 'string' },
          uploaded_by: { type: 'string' },
          published: { type: 'boolean' },
          force_new: { type: 'boolean' },
          user_provided_urls: { type: 'array', items: { type: 'string' } },
          location_hint: { type: 'string' },
          venue_place_id: { type: 'string' },
          extra_context: { type: 'string' },
          ticketing_url: { type: 'string' },
          vision_model: { type: 'string' }
        },
        required: ['image_path', 'uploaded_by']
      }
    },
    {
      type: 'function',
      name: 'event_types',
      description: 'Fetch known event types to guide classification.',
      parameters: { type: 'object', properties: {} }
    },
    {
      type: 'function',
      name: 'scrape_websites',
      description: 'Batch scrape URLs and synthesize summary + structured content.',
      parameters: {
        type: 'object',
        properties: {
          urls: { type: 'array', items: { type: 'string' } },
          poster_text: { type: 'string' },
          poster_id: { type: 'string' },
          run_id: { type: 'string' },
          stage: { type: 'string' }
        },
        required: ['urls']
      }
    },
    {
      type: 'function',
      name: 'vision_analyze',
      description: 'Run vision analysis using the standard vision prompt template.',
      parameters: {
        type: 'object',
        properties: {
          image_path: { type: 'string' },
          context_doc: { type: 'string' },
          location_hint: { type: 'string' },
          extra_context: { type: 'string' },
          existing_event_types: { type: 'array', items: { type: 'string' } }
        },
        required: ['image_path']
      }
    },
    {
      type: 'function',
      name: 'build_context_doc',
      description: 'Build context_document from vision + scraped data + metadata. If vision_result omitted, uses latest vision from this run.',
      parameters: {
        type: 'object',
        properties: {
          vision_result: { type: 'object' },
          scraped_summary: { type: 'string' },
          structured_content: { type: 'string' },
          user_provided_urls: { type: 'array', items: { type: 'string' } },
          location_hint: { type: 'string' },
          extra_context: { type: 'string' },
          website_url: { type: 'string' },
          ticketing_url: { type: 'string' }
        }
      }
    },
    {
      type: 'function',
      name: 'enrich_entities',
      description: 'Run provider-based entity enrichment (Spotify/SoundCloud/Instagram/etc). If vision_result omitted, uses latest vision from this run.',
      parameters: {
        type: 'object',
        properties: {
          vision_result: { type: 'object' },
          user_provided_urls: { type: 'array', items: { type: 'string' } },
          region: { type: 'string' },
          location_hint: { type: 'string' },
          max_entities: { type: 'number' },
          providers: { type: 'array', items: { type: 'string' } },
          use_db_cache: { type: 'boolean' }
        }
      }
    },
    {
      type: 'function',
      name: 'update_context_doc',
      description: 'Append Spotify/SoundCloud enrichment sections to context_document.',
      parameters: {
        type: 'object',
        properties: {
          context_document: { type: 'string' },
          enriched_entities: { type: 'array', items: { type: 'object' } }
        }
      }
    },
    {
      type: 'function',
      name: 'compile_pulse',
      description: 'Generate PulseScript markdown from context_document. Optionally repair with validation errors.',
      parameters: {
        type: 'object',
        properties: {
          context_document: { type: 'string' },
          current_script: { type: 'string' },
          validation_errors: { type: 'array', items: { type: 'string' } }
        }
      }
    },
    {
      type: 'function',
      name: 'validate_pulse',
      description: 'Validate pulse script and extract search_blob.',
      parameters: {
        type: 'object',
        properties: {
          pulse_script: { type: 'string' },
          region: { type: 'string' }
        },
        required: ['pulse_script']
      }
    },
    {
      type: 'function',
      name: 'save_packet',
      description: 'Persist an AgenticPacket JSON artifact to the run directory (no DB writes).',
      parameters: {
        type: 'object',
        properties: {
          packet: { type: 'object' }
        },
        required: ['packet']
      }
    },
    {
      type: 'function',
      name: 'apply_packet',
      description: 'Apply AgenticPacket to the database.',
      parameters: {
        type: 'object',
        properties: {
          packet: { type: 'object' }
        },
        required: ['packet']
      }
    }
  ];
}

function buildInstructions(opts: {
  mode: RunMode;
  imagePath: string;
  adminEmail: string;
  defaultRegion: string;
  runId: string;
  userProvidedUrls?: string[] | null;
  locationHint?: string | null;
  extraContext?: string | null;
  ticketingUrl?: string | null;
  venuePlaceId?: string | null;
}): string {
  const modeLine = opts.mode === 'prepare'
    ? 'MODE: PREPARE (NO DB WRITES). Do NOT call create_poster or apply_packet.'
    : 'MODE: APPLY (DB WRITES ALLOWED). Call create_poster then apply_packet.';

  return [
    'You are the Local Pulse agentic ingestion orchestrator.',
    'Goal: use the provided tools to turn the poster image into structured event data and produce an AgenticPacket (and apply it in APPLY mode).',
    'Rules:',
    '- Use tools for deterministic actions; do not invent URLs or data not present in tool outputs or the poster image.',
    '- Always call event_types before vision_analyze (if it fails, continue with defaults).',
    '- Scraping uses scrape_websites; if URLs are available, scrape BEFORE vision and pass the summary as context_doc to vision_analyze.',
    '- If no URLs are known up front, run vision_analyze without context_doc to extract URLs, then scrape and build context_document (do NOT re-run vision).',
    '- If scraping returns empty but you have poster_text + URLs, retry scrape_websites with poster_text before building context_document.',
    '- Run vision_analyze exactly once per run.',
    '- After vision, build context_document using build_context_doc.',
    '- Enrich entities with enrich_entities tool; then update context_document via update_context_doc.',
    '- Compile pulse script via compile_pulse; validate with validate_pulse (repair up to 2 times if needed).',
    '- Build an AgenticPacket with keys poster_id, poster, vision, events, entities, compiled.',
    '- Use compiled_pulse_script (not pulse_script) in the packet.',
    '- Use search_blob from validate_pulse.',
    '- If moderation.is_safe is false, stop after saving/applying vision-only packet and mark as rejected (no compilation).',
    '- If create_poster returns duplicate=true and force_new is false, stop and report duplicate.',
    `IMAGE_PATH: ${opts.imagePath}`,
    `ADMIN_EMAIL: ${opts.adminEmail}`,
    `DEFAULT_REGION: ${opts.defaultRegion}`,
    `RUN_ID: ${opts.runId}`,
    `USER_PROVIDED_URLS: ${JSON.stringify(opts.userProvidedUrls ?? [])}`,
    `LOCATION_HINT: ${opts.locationHint ?? ''}`,
    `EXTRA_CONTEXT: ${opts.extraContext ?? ''}`,
    `TICKETING_URL: ${opts.ticketingUrl ?? ''}`,
    `VENUE_PLACE_ID: ${opts.venuePlaceId ?? ''}`,
    modeLine
  ].join('\n');
}

class RunLogger {
  private counter = 0;
  constructor(private runDirRef: { path: string }) {}

  async log(label: string, payload: any): Promise<void> {
    this.counter += 1;
    const prefix = String(this.counter).padStart(2, '0');
    const filePath = join(this.runDirRef.path, `${prefix}_${label}.json`);
    await writeJson(filePath, payload);
  }
}

async function ensureRunDir(path: string): Promise<void> {
  await mkdir(path, { recursive: true });
}

async function updateRunDir(runDirRef: { path: string }, newPath: string): Promise<void> {
  if (runDirRef.path === newPath) return;
  await ensureRunDir(join(newPath, '..'));
  await rename(runDirRef.path, newPath).catch(async () => {
    await ensureRunDir(newPath);
  });
  runDirRef.path = newPath;
}

export async function runAgenticPipeline(opts: {
  imagePath: string;
  adminEmailOverride?: string;
  mode: RunMode;
  runId?: string;
  userProvidedUrls?: string[] | null;
  locationHint?: string | null;
  extraContext?: string | null;
  ticketingUrl?: string | null;
  venuePlaceId?: string | null;
}): Promise<{ state: RunState; runDir: string }>
{
  const cfg = loadConfig({ requireGemini: true });
  if (!cfg.geminiApiKey) {
    throw new Error('GEMINI_API_KEY is required for agentic runs');
  }
  const adminEmail = opts.adminEmailOverride ?? cfg.adminEmail;
  const runId = opts.runId ?? randomUUID();
  const root = repoRoot();
  const runRoot = join(root, cfg.runDirRoot);
  const pendingDir = opts.mode === 'prepare' ? join(runRoot, runId) : join(runRoot, '_pending', runId);
  const runDirRef = { path: pendingDir };
  await ensureRunDir(runDirRef.path);

  const state: RunState = {
    runId,
    imagePath: opts.imagePath,
    mode: opts.mode,
    posterId: null,
    userProvidedUrls: uniqUrls(opts.userProvidedUrls ?? []),
    locationHint: opts.locationHint ?? null,
    extraContext: opts.extraContext ?? null,
    ticketingUrl: opts.ticketingUrl ?? null,
    venuePlaceId: opts.venuePlaceId ?? null
  };

  await writeJson(join(runDirRef.path, '00_run.json'), {
    run_id: runId,
    image_path: opts.imagePath,
    mode: opts.mode,
    user_provided_urls: state.userProvidedUrls ?? [],
    location_hint: state.locationHint ?? null,
    extra_context: state.extraContext ?? null,
    ticketing_url: state.ticketingUrl ?? null,
    venue_place_id: state.venuePlaceId ?? null,
    created_at: new Date().toISOString()
  });

  const logger = new RunLogger(runDirRef);
  const gemini = createGeminiClient({ apiKey: cfg.geminiApiKey, model: cfg.geminiModel });

  const toolHandlers: Record<string, (args: any) => Promise<any>> = {
    create_poster: async (args: any) => {
      if (opts.mode === 'prepare') {
        throw new Error('create_poster is disabled in prepare mode');
      }
      const imagePath = args.image_path || opts.imagePath;
      const uploadedBy = args.uploaded_by || adminEmail;
      const parsedUserUrls = coerceStringList(args.user_provided_urls);
      if (parsedUserUrls) {
        state.userProvidedUrls = uniqUrls([...(state.userProvidedUrls ?? []), ...parsedUserUrls]);
      }
      const userProvidedUrls = parsedUserUrls ?? state.userProvidedUrls;

      if (typeof args.location_hint === 'string') {
        state.locationHint = args.location_hint;
      }
      if (typeof args.extra_context === 'string') {
        state.extraContext = args.extra_context;
      }
      if (typeof args.ticketing_url === 'string') {
        state.ticketingUrl = args.ticketing_url;
      }
      if (typeof args.venue_place_id === 'string') {
        state.venuePlaceId = args.venue_place_id;
      }

      const locationHint = state.locationHint ?? undefined;
      const extraContext = state.extraContext ?? undefined;
      const ticketingUrl = state.ticketingUrl ?? undefined;
      const venuePlaceId = state.venuePlaceId ?? undefined;
      const visionModel = typeof args.vision_model === 'string' ? args.vision_model : cfg.geminiModel;
      const result = await gatewayCreatePoster({
        imagePath,
        uploadedBy,
        publish: Boolean(args.published),
        forceNew: Boolean(args.force_new),
        userProvidedUrls,
        locationHint,
        venuePlaceId,
        extraContext,
        ticketingUrl,
        visionModel
      });
      state.created = result;
      state.posterId = result.poster_id ?? result.existing_poster_id ?? null;
      if (state.posterId) {
        const finalRunDir = join(runRoot, state.posterId, runId);
        await updateRunDir(runDirRef, finalRunDir);
      }
      return result;
    },
    event_types: async () => {
      const result = await gatewayEventTypes({});
      return result;
    },
    scrape_websites: async (args: any) => {
      const urls = coerceStringList(args.urls) ?? state.userProvidedUrls ?? [];
      const limited = urls.slice(0, cfg.maxScrapeUrls);
      const result = await gatewayScrapeWebsites({
        urls: limited,
        posterText: args.poster_text || state.vision?.poster_text || undefined,
        posterId: args.poster_id || state.posterId || undefined,
        runId: args.run_id || runId,
        stage: args.stage || 'agentic_gateway'
      });
      state.scrape = result;
      return result;
    },
    vision_analyze: async (args: any) => {
      if (typeof args.location_hint === 'string') {
        state.locationHint = args.location_hint;
      }
      if (typeof args.extra_context === 'string') {
        state.extraContext = args.extra_context;
      }

      let contextDoc = typeof args.context_doc === 'string' ? args.context_doc : '';
      if (!contextDoc && state.scrape?.summary) {
        contextDoc = state.scrape.summary;
      }

      if (!contextDoc && state.userProvidedUrls && state.userProvidedUrls.length > 0) {
        const autoScrape = await gatewayScrapeWebsites({
          urls: state.userProvidedUrls.slice(0, cfg.maxScrapeUrls),
          posterText: args.poster_text || undefined,
          posterId: state.posterId || undefined,
          runId,
          stage: 'agentic_gateway'
        });
        state.scrape = autoScrape;
        contextDoc = autoScrape.summary || '';
      }

      let existingTypes = Array.isArray(args.existing_event_types) ? args.existing_event_types : [];
      if (existingTypes.length === 0) {
        try {
          const fetched = await gatewayEventTypes({});
          if (Array.isArray(fetched)) {
            existingTypes = fetched;
          }
        } catch (err: any) {
          await logger.log('tool_event_types_error', { error: err?.message ?? String(err) });
        }
      }

      const prompt = await buildVisionPrompt({
        contextDoc,
        locationHint: state.locationHint ?? '',
        extraContext: state.extraContext ?? '',
        existingEventTypes: existingTypes
      });
      const vision = await generateJsonWithImage(
        gemini,
        prompt,
        args.image_path || opts.imagePath,
        VisionNormalizedSchema,
        { temperature: 0.1, maxOutputTokens: cfg.visionMaxTokens }
      );
      state.vision = vision;
      state.userProvidedUrls = uniqUrls([
        ...(state.userProvidedUrls ?? []),
        vision?.website?.url,
        ...(vision?.website?.other_urls ?? []),
        ...extractUrlsFromText(vision?.poster_text)
      ]);
      return vision;
    },
    build_context_doc: async (args: any) => {
      const visionResult = args.vision_result || state.vision || {};
      const locationHint = typeof args.location_hint === 'string' ? args.location_hint : state.locationHint ?? '';
      const extraContext = typeof args.extra_context === 'string' ? args.extra_context : state.extraContext ?? '';
      const ticketingUrl = typeof args.ticketing_url === 'string' ? args.ticketing_url : state.ticketingUrl ?? undefined;
      const hasScrape =
        Boolean(args.scraped_summary) ||
        Boolean(args.structured_content) ||
        Boolean(state.scrape?.summary) ||
        Boolean(state.scrape?.structured_content);
      if (
        !hasScrape &&
        state.userProvidedUrls &&
        state.userProvidedUrls.length > 0 &&
        typeof visionResult?.poster_text === 'string' &&
        visionResult.poster_text.trim().length > 0
      ) {
        const retryScrape = await gatewayScrapeWebsites({
          urls: state.userProvidedUrls.slice(0, cfg.maxScrapeUrls),
          posterText: visionResult.poster_text,
          posterId: state.posterId || undefined,
          runId,
          stage: 'agentic_gateway'
        });
        state.scrape = retryScrape;
      }
      const input = {
        poster_text: visionResult?.poster_text ?? '',
        vision_context: visionResult?.vision_context ?? {},
        events: visionResult?.events ?? [],
        entities: visionResult?.entities ?? [],
        scraped_content: args.scraped_summary || state.scrape?.summary || '',
        event_page_content: args.structured_content || state.scrape?.structured_content || '',
        user_provided_urls: coerceStringList(args.user_provided_urls) || state.userProvidedUrls || undefined,
        location_hint: locationHint,
        extra_context: extraContext,
        website_url: args.website_url || undefined,
        ticketing_url: ticketingUrl,
        enriched_entities: args.enriched_entities || undefined
      };
      const result = await gatewayBuildContext({ input, runDir: runDirRef.path });
      state.contextDoc = result.context_document;
      return result;
    },
    enrich_entities: async (args: any) => {
      const visionResult = args.vision_result || state.vision || {};
      const visionPath = join(runDirRef.path, `vision_${runId}.json`);
      await writeJson(visionPath, visionResult);
      const urlsPayload = coerceStringList(args.user_provided_urls) ?? state.userProvidedUrls ?? null;
      const urlsPath = urlsPayload ? join(runDirRef.path, `urls_${runId}.json`) : null;
      if (urlsPath) {
        await writeJson(urlsPath, urlsPayload);
      }
      const providers = Array.isArray(args.providers) ? args.providers.join(',') : undefined;
      const useDbCache =
        typeof args.use_db_cache === 'boolean' ? args.use_db_cache : opts.mode === 'apply';
      const result = await gatewayEnrichEntities({
        visionPath,
        urlsPath: urlsPath ?? undefined,
        region: args.region || cfg.defaultRegion,
        locationHint: args.location_hint || state.locationHint || undefined,
        maxEntities: args.max_entities ? Number(args.max_entities) : undefined,
        providers,
        runId: runId,
        useDbCache
      });
      state.enrichedEntities = result;
      return result;
    },
    update_context_doc: async (args: any) => {
      const contextDocument = args.context_document || state.contextDoc || '';
      const enrichedEntities = args.enriched_entities || state.enrichedEntities || [];
      const result = await gatewayUpdateContext({
        context: contextDocument,
        enrichedEntities,
        runDir: runDirRef.path
      });
      state.updatedContextDoc = result.context_document;
      return result;
    },
    compile_pulse: async (args: any) => {
      const contextDocument = args.context_document || state.updatedContextDoc || state.contextDoc || '';
      if (!contextDocument) {
        throw new Error('compile_pulse requires context_document');
      }
      const compilerPrompt = await loadCompilerPrompt();

      let prompt = `${compilerPrompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n${contextDocument}`;

      if (args.current_script && Array.isArray(args.validation_errors) && args.validation_errors.length > 0) {
        const lines: string[] = [];
        lines.push('You previously generated a pulse script, but it failed deterministic validation.');
        lines.push('Your job: output a corrected script that passes validation.');
        lines.push('Do NOT add commentary. Output ONLY the corrected markdown pulse script.');
        lines.push('---');
        lines.push('VALIDATION_ERRORS:');
        lines.push(JSON.stringify(args.validation_errors, null, 2));
        lines.push('---');
        lines.push('CURRENT_SCRIPT:');
        lines.push(String(args.current_script));
        lines.push('---');
        lines.push('RE-READ THE COMPILER SPEC BELOW AND FIX THE SCRIPT ACCORDINGLY:');
        prompt = `${compilerPrompt}\n\n${lines.join('\n')}`;
      }

      const raw = await generateText(gemini, prompt, {
        temperature: 0.3,
        maxOutputTokens: cfg.compilerMaxTokens
      });
      const cleaned = cleanPulseScript(raw);
      const headlinerUrl = extractHeadlinerSpotifyUrl(contextDocument);
      const deduped = dedupeHeadlinerSpotify(cleaned, headlinerUrl);
      state.compiledScript = deduped;
      return { pulse_script: deduped };
    },
    validate_pulse: async (args: any) => {
      const script = args.pulse_script || state.compiledScript;
      if (!script) {
        throw new Error('validate_pulse requires pulse_script');
      }
      const region = args.region || cfg.defaultRegion;
      const result = await gatewayValidatePulse({ script, region, runDir: runDirRef.path });
      state.validation = result;
      return result;
    },
    save_packet: async (args: any) => {
      state.packet = args.packet;
      await writeJson(join(runDirRef.path, 'agentic_packet.json'), args.packet);
      return { saved: true };
    },
    apply_packet: async (args: any) => {
      if (opts.mode === 'prepare') {
        throw new Error('apply_packet is disabled in prepare mode');
      }
      state.packet = args.packet;
      await writeJson(join(runDirRef.path, 'agentic_packet.json'), args.packet);
      const result = await gatewayApplyPacket({ packet: args.packet, runDir: runDirRef.path });
      state.applyResult = result;
      return result;
    }
  };

  const toolDeclarations = buildToolDeclarations();
  const instructions = buildInstructions({
    mode: opts.mode,
    imagePath: opts.imagePath,
    adminEmail,
    defaultRegion: cfg.defaultRegion,
    runId,
    userProvidedUrls: state.userProvidedUrls,
    locationHint: state.locationHint,
    extraContext: state.extraContext,
    ticketingUrl: state.ticketingUrl,
    venuePlaceId: state.venuePlaceId
  });

  const imageBytes = await readFile(opts.imagePath);
  const imageBase64 = imageBytes.toString('base64');
  const imagePart = { type: 'image', data: imageBase64, mime_type: mimeTypeFromPath(opts.imagePath) };

  const initialInteraction = await gemini.client.interactions.create({
    model: cfg.geminiModel,
    tools: toolDeclarations,
    input: [{ type: 'text', text: instructions }, imagePart]
  });

  let interactionId: string | null =
    initialInteraction.id || initialInteraction.interaction_id || initialInteraction.interactionId || null;
  let outputs: any[] = extractOutputs(initialInteraction);

  for (let step = 0; step < MAX_AGENT_STEPS; step += 1) {
    const functionCalls = extractFunctionCalls(outputs);
    if (functionCalls.length === 0) {
      const text = extractOutputText(outputs);
      await writeJson(join(runDirRef.path, 'agent_final_output.json'), { text });
      break;
    }

    const functionResponses: any[] = [];
    for (const call of functionCalls) {
      const handler = toolHandlers[call.name];
      if (!handler) {
        functionResponses.push({
          type: 'function_result',
          call_id: call.id ?? `${call.name}-${step}`,
          name: call.name,
          is_error: true,
          result: { error: `Unknown tool: ${call.name}` }
        });
        continue;
      }

      try {
        await logger.log(`tool_${call.name}_input`, { args: call.args });
        const result = await handler(call.args || {});
        await logger.log(`tool_${call.name}_output`, { result });
        functionResponses.push({
          type: 'function_result',
          call_id: call.id ?? `${call.name}-${step}`,
          name: call.name,
          result
        });
      } catch (err: any) {
        const message = err?.message ?? String(err);
        await logger.log(`tool_${call.name}_error`, { error: message });
        functionResponses.push({
          type: 'function_result',
          call_id: call.id ?? `${call.name}-${step}`,
          name: call.name,
          is_error: true,
          result: { error: message }
        });
      }
    }

    await writeJson(join(runDirRef.path, `step_${step + 1}_function_responses.json`), functionResponses);

    const followup = await gemini.client.interactions.create({
      model: cfg.geminiModel,
      tools: toolDeclarations,
      input: functionResponses,
      previous_interaction_id: interactionId || undefined
    });

    interactionId = followup.id || followup.interaction_id || followup.interactionId || interactionId;
    outputs = extractOutputs(followup);
  }

  state.posterId = state.posterId || (state.packet?.poster_id ?? null);
  state.runId = runId;

  if (opts.mode === 'prepare' && !state.packet) {
    const region = inferRegion(cfg.defaultRegion);
    const fallbackPacket = {
      poster_id: '__PENDING__',
      actor_email: adminEmail,
      run_id: runId,
      mode: 'overwrite',
      poster: {
        uploaded_by: adminEmail,
        region,
        user_provided_urls: state.userProvidedUrls ?? [],
        location_hint: state.locationHint ?? undefined,
        extra_context: state.extraContext ?? undefined,
        ticketing_url: state.ticketingUrl ?? undefined,
        venue_data: state.venuePlaceId ? { place_id: state.venuePlaceId } : undefined
      },
      vision: state.vision
        ? {
            vision_model: cfg.geminiModel,
            vision_result: state.vision,
            context_document: state.updatedContextDoc || state.contextDoc || ''
          }
        : undefined,
      events: state.vision?.events ?? [],
      entities: state.enrichedEntities ?? state.vision?.entities ?? [],
      compiled: state.compiledScript
        ? {
            compiled_pulse_script: state.compiledScript,
            search_blob: state.validation?.search_blob,
            published: false
          }
        : undefined,
      notes: 'agentic-gateway: prepare fallback packet'
    };
    state.packet = fallbackPacket;
    await writeJson(join(runDirRef.path, 'agentic_packet.json'), fallbackPacket);
  }

  if (opts.mode === 'apply' && !state.applyResult && state.packet) {
    const fallbackApply = await gatewayApplyPacket({ packet: state.packet, runDir: runDirRef.path });
    state.applyResult = fallbackApply;
    await writeJson(join(runDirRef.path, 'apply_result_fallback.json'), fallbackApply);
  }

  return { state, runDir: runDirRef.path };
}
