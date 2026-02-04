import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { promises as fs } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Type } from '@sinclair/typebox';
import { Value } from '@sinclair/typebox/value';

type ToolSchema = unknown;

type ToolExecute = (args: unknown) => Promise<unknown>;

type ToolDefinition = {
  name: string;
  description: string;
  parameters: ToolSchema;
  schema: ToolSchema;
  execute: ToolExecute;
};

type ValueErrorLike = {
  value: unknown;
  schema?: { type?: string };
  path?: string;
  message?: string;
};

type CandidateTypeValue = 'event' | 'ticketing' | 'entity';

const repoRoot = process.env.LP_REPO_ROOT || process.cwd();
const pythonBin = process.env.PYTHON_BIN || 'python';

const ANSI_ESCAPE_REGEX = /\u001b\[[0-9;]*[a-zA-Z]/g;

const searchOverridesSchema = Type.Optional(Type.Record(Type.String(), Type.Any()));

const candidateTypeSchema = Type.Union([
  Type.Literal('event'),
  Type.Literal('ticketing'),
  Type.Literal('entity'),
]);

const candidateTypeValues = new Set<CandidateTypeValue>(['event', 'ticketing', 'entity']);
const MAX_CANDIDATE_URLS = 25;

let lastSearchPlanContext: Record<string, unknown> | null = null;
let lastPageMetadata: Record<string, unknown> | null = null;
let lastVisionResult: Record<string, unknown> | null = null;
let lastRankedCandidates: {
  event?: Record<string, unknown>[];
  ticketing?: Record<string, unknown>[];
  entity?: Record<string, unknown>[];
} | null = null;

const searchSchema = Type.Object({
  query: Type.String({ minLength: 1 }),
  candidateType: Type.Optional(candidateTypeSchema),
  overrides: searchOverridesSchema,
  runId: Type.Optional(Type.String()),
  stage: Type.Optional(Type.String()),
});

const searchBatchSchema = Type.Object({
  queries: Type.Array(
    Type.Object({
      query: Type.String({ minLength: 1 }),
      candidateType: Type.Optional(candidateTypeSchema),
      stage: Type.Optional(Type.String()),
    }),
    { minItems: 1 }
  ),
  overrides: searchOverridesSchema,
  runId: Type.Optional(Type.String()),
});

const buildSearchPlanSchema = Type.Object({
  pageMetadata: Type.Optional(Type.Record(Type.String(), Type.Any())),
  page_metadata: Type.Optional(Type.Record(Type.String(), Type.Any())),
  visionResult: Type.Optional(Type.Record(Type.String(), Type.Any())),
  vision_result: Type.Optional(Type.Record(Type.String(), Type.Any())),
  vision: Type.Optional(Type.Record(Type.String(), Type.Any())),
  locationHint: Type.Optional(Type.String()),
  extraContext: Type.Optional(Type.String()),
});

const rankSchema = Type.Object({
  context: Type.Record(Type.String(), Type.Any()),
  candidates: Type.Array(Type.Record(Type.String(), Type.Any())),
  candidateType: Type.Optional(candidateTypeSchema),
});

const candidateEvidenceSchema = Type.Object(
  {
    matched_fields: Type.Optional(Type.Union([Type.Array(Type.String()), Type.Null()])),
    domain: Type.Optional(Type.Union([Type.String(), Type.Null()])),
    highlights: Type.Optional(Type.Union([Type.Array(Type.String()), Type.Null()])),
    score_components: Type.Optional(
      Type.Union([Type.Record(Type.String(), Type.Number()), Type.Null()])
    ),
    confidence: Type.Optional(Type.Union([Type.Number(), Type.Null()])),
    low_confidence: Type.Optional(Type.Union([Type.Boolean(), Type.Null()])),
    notes: Type.Optional(Type.Union([Type.Array(Type.String()), Type.Null()])),
  },
  { additionalProperties: true }
);

const candidateSchema = Type.Object(
  {
    candidate_type: Type.Optional(candidateTypeSchema),
    candidateType: Type.Optional(candidateTypeSchema),
    url: Type.String({ minLength: 1 }),
    title: Type.Optional(Type.Union([Type.String(), Type.Null()])),
    domain: Type.Optional(Type.Union([Type.String(), Type.Null()])),
    published_at: Type.Optional(Type.Union([Type.String(), Type.Null()])),
    publishedDate: Type.Optional(Type.Union([Type.String(), Type.Null()])),
    highlights: Type.Optional(Type.Union([Type.Array(Type.String()), Type.Null()])),
    score: Type.Optional(Type.Union([Type.Number(), Type.Null()])),
    evidence: Type.Optional(Type.Union([candidateEvidenceSchema, Type.Null()])),
    source: Type.Optional(Type.Union([Type.String(), Type.Null()])),
  },
  { additionalProperties: true }
);

const rankBatchSchema = Type.Object(
  {
    context: Type.Optional(Type.Record(Type.String(), Type.Any())),
    candidates: Type.Object(
      {
        event: Type.Optional(Type.Array(candidateSchema)),
        ticketing: Type.Optional(Type.Array(candidateSchema)),
        entity: Type.Optional(Type.Array(candidateSchema)),
      },
      { additionalProperties: true }
    ),
  },
  { additionalProperties: true }
);

const buildInputsSchema = Type.Object({
  context: Type.Optional(Type.Record(Type.String(), Type.Any())),
  eventCandidate: Type.Optional(Type.Union([candidateSchema, Type.Null()])),
  ticketingCandidate: Type.Optional(Type.Union([candidateSchema, Type.Null()])),
  entityCandidates: Type.Optional(Type.Array(candidateSchema)),
});

const validateInputsSchema = Type.Object(
  {
    userProvidedUrls: Type.Optional(Type.Array(Type.String())),
    user_provided_urls: Type.Optional(Type.Array(Type.String())),
    locationHint: Type.Optional(Type.String()),
    location_hint: Type.Optional(Type.String()),
    venuePlaceId: Type.Optional(Type.String()),
    venue_place_id: Type.Optional(Type.String()),
    extraContext: Type.Optional(Type.String()),
    extra_context: Type.Optional(Type.String()),
    ticketingUrl: Type.Optional(Type.String()),
    ticketing_url: Type.Optional(Type.String()),
  },
  { additionalProperties: true }
);

const scrapeSchema = Type.Object({
  urls: Type.Array(Type.String(), { minItems: 1 }),
  posterText: Type.Optional(Type.String()),
  runId: Type.Optional(Type.String()),
  stage: Type.Optional(Type.String()),
  mode: Type.Optional(Type.String()),
});

const updateContextSchema = Type.Object({
  payload: Type.Record(Type.String(), Type.Any()),
});

const prepareMediaSchema = Type.Object({
  filePath: Type.String({ minLength: 1 }),
  filename: Type.Optional(Type.String()),
  contentType: Type.Optional(Type.String()),
  mediaType: Type.Optional(Type.String()),
  transcode: Type.Optional(Type.Boolean()),
  extractPosterFrame: Type.Optional(Type.Boolean()),
});

const embedMediaSchema = Type.Object({
  filePath: Type.String({ minLength: 1 }),
  minSimilarity: Type.Optional(Type.Number()),
  topN: Type.Optional(Type.Integer({ minimum: 1 })),
});

const stageMediaSchema = Type.Object({
  filePath: Type.String({ minLength: 1 }),
  runId: Type.String({ minLength: 1 }),
  suffix: Type.Optional(Type.String()),
  previewPath: Type.Optional(Type.String()),
  previewSuffix: Type.Optional(Type.String()),
});

const checkDuplicatesSchema = Type.Object({
  similarPosters: Type.Array(Type.Record(Type.String(), Type.Any())),
  minSimilarity: Type.Number(),
});

const validateUrlsSchema = Type.Object({
  urls: Type.Array(Type.String(), { minItems: 1 }),
});

const resolveVenueSchema = Type.Object({
  entities: Type.Array(Type.Record(Type.String(), Type.Any())),
  posterText: Type.Optional(Type.String()),
  locationHint: Type.Optional(Type.String()),
  userUrls: Type.Optional(Type.Array(Type.String())),
  websiteUrl: Type.Optional(Type.String()),
  ticketingUrl: Type.Optional(Type.String()),
});

const rankEntitiesSchema = Type.Object({
  entities: Type.Array(Type.Record(Type.String(), Type.Any())),
  maxCount: Type.Optional(Type.Integer({ minimum: 1 })),
  eventTitle: Type.Optional(Type.String()),
  performers: Type.Optional(Type.Array(Type.String())),
});

const moderateContentSchema = Type.Object({
  visionResult: Type.Record(Type.String(), Type.Any()),
});

const contextMatcherSchema = Type.Object({
  contextDocument: Type.String(),
  entity: Type.Record(Type.String(), Type.Any()),
  candidates: Type.Array(Type.Record(Type.String(), Type.Any())),
  posterId: Type.Optional(Type.String()),
});

const compilePulseSchema = Type.Object({
  contextDocument: Type.String(),
  verifierGuidance: Type.Optional(Type.String()),
  maxTokens: Type.Optional(Type.Integer({ minimum: 1 })),
  runId: Type.Optional(Type.String()),
});

const validatePulseSchema = Type.Object({
  script: Type.String(),
  region: Type.Optional(Type.String()),
});

const enrichProviderSchema = Type.Object({
  entities: Type.Array(Type.Record(Type.String(), Type.Any())),
  region: Type.Optional(Type.String()),
  locationHint: Type.Optional(Type.String()),
  userUrls: Type.Optional(Type.Array(Type.String())),
  searchContext: Type.Optional(Type.String()),
  runId: Type.Optional(Type.String()),
  force: Type.Optional(Type.Boolean()),
});

const emitPreparedBundleSchema = Type.Object(
  {
    preparedBundle: Type.Optional(Type.Record(Type.String(), Type.Any())),
    preparedBundleSummary: Type.Optional(Type.Record(Type.String(), Type.Any())),
    warnings: Type.Optional(Type.Array(Type.String())),
    status: Type.Optional(Type.String()),
  },
  { additionalProperties: true }
);

const visionAnalyzeSchema = Type.Object({
  imagePath: Type.String({ minLength: 1 }),
  contextDoc: Type.Optional(Type.String()),
  locationHint: Type.Optional(Type.String()),
  extraContext: Type.Optional(Type.String()),
  existingEventTypes: Type.Optional(Type.Array(Type.String())),
  maxTokens: Type.Optional(Type.Integer({ minimum: 1 })),
  posterId: Type.Optional(Type.String()),
  runId: Type.Optional(Type.String()),
  stage: Type.Optional(Type.String()),
});

const getExistingEventTypesSchema = Type.Object({
  databaseUrl: Type.Optional(Type.String()),
});


const searchSchemaJson = searchSchema;
const searchBatchSchemaJson = searchBatchSchema;
const buildSearchPlanSchemaJson = buildSearchPlanSchema;
const rankSchemaJson = rankSchema;
const rankBatchSchemaJson = rankBatchSchema;
const buildInputsSchemaJson = buildInputsSchema;
const validateInputsSchemaJson = validateInputsSchema;
const scrapeSchemaJson = scrapeSchema;
const updateContextSchemaJson = updateContextSchema;
const prepareMediaSchemaJson = prepareMediaSchema;
const embedMediaSchemaJson = embedMediaSchema;
const stageMediaSchemaJson = stageMediaSchema;
const checkDuplicatesSchemaJson = checkDuplicatesSchema;
const validateUrlsSchemaJson = validateUrlsSchema;
const resolveVenueSchemaJson = resolveVenueSchema;
const rankEntitiesSchemaJson = rankEntitiesSchema;
const moderateContentSchemaJson = moderateContentSchema;
const contextMatcherSchemaJson = contextMatcherSchema;
const compilePulseSchemaJson = compilePulseSchema;
const validatePulseSchemaJson = validatePulseSchema;
const enrichProviderSchemaJson = enrichProviderSchema;
const emitPreparedBundleSchemaJson = emitPreparedBundleSchema;
const visionAnalyzeSchemaJson = visionAnalyzeSchema;
const getExistingEventTypesSchemaJson = getExistingEventTypesSchema;

function formatErrors(errors: ValueErrorLike[]) {
  return errors.map((error) => {
    const received = Array.isArray(error.value)
      ? 'array'
      : error.value === null
        ? 'null'
        : typeof error.value;
    return {
      code: 'invalid_type',
      expected: error.schema?.type ?? 'unknown',
      received,
      path: error.path ? error.path.split('/').filter(Boolean) : [],
      message: error.message,
    };
  });
}

function parseWithSchema<T>(schema: ToolSchema, args: T): T {
  const errors = [...Value.Errors(schema as never, args)] as ValueErrorLike[];
  if (errors.length > 0) {
    const error = new Error(JSON.stringify(formatErrors(errors)));
    error.name = 'SchemaValidationError';
    throw error;
  }
  return args;
}

type BuildSearchPlanPayload = {
  pageMetadata?: Record<string, unknown>;
  page_metadata?: Record<string, unknown>;
  visionResult?: Record<string, unknown>;
  vision_result?: Record<string, unknown>;
  vision?: Record<string, unknown>;
  extraContext?: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value));
}

type DefaultSearchPlanInputs = {
  pageMetadata?: Record<string, unknown>;
  visionResult?: Record<string, unknown>;
};

export function setDefaultSearchPlanInputs(inputs: DefaultSearchPlanInputs): void {
  if (isRecord(inputs.pageMetadata)) {
    lastPageMetadata = inputs.pageMetadata;
  }
  if (isRecord(inputs.visionResult)) {
    lastVisionResult = inputs.visionResult;
  }
}

function getStringField(payload: Record<string, unknown>, keys: string[]): string | undefined {
  for (const key of keys) {
    const raw = payload[key];
    if (typeof raw === 'string' && raw.trim()) {
      return raw.trim();
    }
  }
  return undefined;
}

function getStringArrayField(payload: Record<string, unknown>, keys: string[]): string[] {
  for (const key of keys) {
    const raw = payload[key];
    if (Array.isArray(raw)) {
      return raw
        .map((item) => (typeof item === 'string' ? item.trim() : String(item)))
        .filter((item) => item.length > 0);
    }
    if (typeof raw === 'string' && raw.trim()) {
      return [raw.trim()];
    }
  }
  return [];
}

function normalizeHandle(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return '';
  return trimmed.startsWith('@') ? trimmed.slice(1) : trimmed;
}

function buildInstagramProfileUrls(handles: string[]): string[] {
  const urls: string[] = [];
  for (const handle of handles) {
    const normalized = normalizeHandle(handle);
    if (!normalized) continue;
    urls.push(`https://www.instagram.com/${normalized}/`);
  }
  return Array.from(new Set(urls));
}

function extractUrlsFromText(text: string): string[] {
  const matches = text.match(/https?:\/\/\S+/g) ?? [];
  const cleaned = matches.map((url) => url.replace(/[),.;!?]+$/, ''));
  return Array.from(new Set(cleaned));
}

function buildMetadataExtraContext(metadata: Record<string, unknown>): string | undefined {
  const caption = getStringField(metadata, ['caption_text', 'captionText']);
  const mentions = getStringArrayField(metadata, ['mentions']);
  const tagged = getStringArrayField(metadata, ['tagged_accounts', 'taggedAccounts']);
  const hashtags = getStringArrayField(metadata, ['hashtags']);
  const postUrl = getStringField(metadata, ['post_url', 'postUrl']);
  const locationName = getStringField(metadata, ['location_name', 'locationName']);
  const locationUrl = getStringField(metadata, ['location_url', 'locationUrl']);
  const captionUrls = getStringArrayField(metadata, ['caption_urls', 'captionUrls']);

  const lines: string[] = [];
  if (locationName) {
    lines.push(`Location: ${locationName}`);
  }
  if (postUrl) {
    lines.push(`Social URLs: ${postUrl}`);
  }
  if (locationUrl) {
    lines.push(`Location URL: ${locationUrl}`);
  }
  if (mentions.length) {
    lines.push(`Mentions: ${mentions.join(', ')}`);
    const mentionUrls = buildInstagramProfileUrls(mentions);
    if (mentionUrls.length) {
      lines.push(`Mention URLs: ${mentionUrls.join(' ')}`);
    }
  }
  if (tagged.length) {
    lines.push(`Tagged accounts: ${tagged.join(', ')}`);
    const taggedUrls = buildInstagramProfileUrls(tagged);
    if (taggedUrls.length) {
      lines.push(`Tagged URLs: ${taggedUrls.join(' ')}`);
    }
  }
  if (hashtags.length) {
    lines.push(`Hashtags: ${hashtags.join(', ')}`);
  }
  const captionText = caption?.trim();
  if (captionText) {
    lines.push('Caption:');
    lines.push(captionText);
    const captionLinks = captionUrls.length
      ? captionUrls
      : extractUrlsFromText(captionText);
    if (captionLinks.length) {
      lines.push(`Caption URLs: ${captionLinks.join(' ')}`);
    }
  }
  if (!lines.length) {
    return undefined;
  }
  return lines.join('\n');
}

function collectCandidateUrls(...groups: Array<Array<Record<string, unknown>> | undefined>): string[] {
  const urls: string[] = [];
  for (const group of groups) {
    if (!group) continue;
    for (const candidate of group) {
      if (!candidate || typeof candidate !== 'object') continue;
      const raw = candidate.url;
      if (typeof raw === 'string') {
        const trimmed = raw.trim();
        if (trimmed) urls.push(trimmed);
      }
    }
  }
  const deduped = Array.from(new Set(urls));
  if (MAX_CANDIDATE_URLS && deduped.length > MAX_CANDIDATE_URLS) {
    return deduped.slice(0, MAX_CANDIDATE_URLS);
  }
  return deduped;
}

function parseExtraContext(extraContext?: string): Record<string, unknown> | null {
  if (!extraContext) {
    return null;
  }
  const trimmed = extraContext.trim();
  if (!trimmed.startsWith('{')) {
    return null;
  }
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    return isRecord(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function resolveBuildSearchPlanPayload(
  payload: BuildSearchPlanPayload
): { pageMetadata: Record<string, unknown>; visionResult?: Record<string, unknown> } {
  if (isRecord(payload.pageMetadata)) {
    return {
      pageMetadata: payload.pageMetadata,
      visionResult: isRecord(payload.visionResult) ? payload.visionResult : undefined,
    };
  }
  if (isRecord(payload.page_metadata)) {
    return {
      pageMetadata: payload.page_metadata,
      visionResult: isRecord(payload.visionResult) ? payload.visionResult : undefined,
    };
  }

  const parsedExtra = parseExtraContext(payload.extraContext);
  const extraMetadata = isRecord(parsedExtra?.pageMetadata)
    ? parsedExtra?.pageMetadata
    : isRecord(parsedExtra?.page_metadata)
      ? parsedExtra?.page_metadata
      : undefined;
  const extraVision = isRecord(parsedExtra?.visionResult)
    ? parsedExtra?.visionResult
    : isRecord(parsedExtra?.vision_result)
      ? parsedExtra?.vision_result
      : isRecord(parsedExtra?.vision)
        ? parsedExtra?.vision
        : undefined;

  return {
    pageMetadata: extraMetadata ?? lastPageMetadata ?? {},
    visionResult: extraVision ?? lastVisionResult ?? undefined,
  };
}

export function resolveRankBatchContext(payload: { context?: unknown }): Record<string, unknown> {
  if (isRecord(payload.context)) {
    lastSearchPlanContext = payload.context;
    return payload.context;
  }
  if (lastSearchPlanContext) {
    return lastSearchPlanContext;
  }
  return {};
}

function normalizeCandidateInput(
  candidate: unknown,
  fallbackType: CandidateTypeValue
): Record<string, unknown> | null {
  if (!candidate || typeof candidate !== 'object') {
    return null;
  }
  const raw = candidate as Record<string, unknown>;
  const url = typeof raw.url === 'string' ? raw.url.trim() : '';
  if (!url) {
    return null;
  }
  const rawType =
    typeof raw.candidate_type === 'string'
      ? raw.candidate_type
      : typeof raw.candidateType === 'string'
        ? raw.candidateType
        : null;
  const candidateType =
    rawType && candidateTypeValues.has(rawType as CandidateTypeValue)
      ? (rawType as CandidateTypeValue)
      : fallbackType;
  return {
    ...raw,
    candidate_type: candidateType,
    url,
  };
}

function normalizeCandidateArray(
  candidates: unknown,
  fallbackType: CandidateTypeValue
): Array<Record<string, unknown>> {
  if (!Array.isArray(candidates)) {
    return [];
  }
  return candidates
    .map((candidate) => normalizeCandidateInput(candidate, fallbackType))
    .filter((candidate): candidate is Record<string, unknown> => Boolean(candidate));
}

function normalizeBuildInputsArgs(args: Record<string, unknown>): Record<string, unknown> {
  const normalized: Record<string, unknown> = { ...args };
  if ('eventCandidate' in normalized) {
    normalized.eventCandidate = normalizeCandidateInput(normalized.eventCandidate, 'event');
  }
  if ('ticketingCandidate' in normalized) {
    normalized.ticketingCandidate = normalizeCandidateInput(
      normalized.ticketingCandidate,
      'ticketing'
    );
  }
  if ('entityCandidates' in normalized) {
    normalized.entityCandidates = normalizeCandidateArray(
      normalized.entityCandidates,
      'entity'
    );
  }
  return normalized;
}

async function writeTempJson(payload: unknown): Promise<string> {
  const filename = `agentic-${randomUUID()}.json`;
  const filepath = join(tmpdir(), filename);
  await fs.writeFile(filepath, JSON.stringify(payload), 'utf-8');
  return filepath;
}

async function writeTempText(payload: string): Promise<string> {
  const filename = `agentic-${randomUUID()}.txt`;
  const filepath = join(tmpdir(), filename);
  await fs.writeFile(filepath, payload ?? '', 'utf-8');
  return filepath;
}

function runPythonCli(args: string[]): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const child = spawn(pythonBin, ['-m', 'apps.agent.cli', ...args], {
      cwd: repoRoot,
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    child.stdout.on('data', (chunk) => {
      stdout += chunk.toString();
    });
    child.stderr.on('data', (chunk) => {
      stderr += chunk.toString();
    });

    child.on('error', (err) => reject(err));
    child.on('close', (code) => {
      if (code !== 0) {
        reject(new Error(`Python CLI failed (${code}): ${stderr.trim()}`));
        return;
      }
      try {
        resolve(extractJsonPayload(stdout, stderr));
      } catch (err) {
        reject(new Error(`Failed to parse CLI JSON output: ${err}`));
      }
    });
  });
}

function stripAnsi(value: string): string {
  return value.replace(ANSI_ESCAPE_REGEX, '');
}

function extractJsonPayload(stdout: string, stderr: string): unknown {
  const cleaned = stripAnsi(stdout).trim();
  if (!cleaned) {
    const debug = stderr.trim();
    throw new Error(debug ? `Empty stdout. stderr: ${debug}` : 'Empty stdout.');
  }

  try {
    return JSON.parse(cleaned);
  } catch {
    // Fall through to multi-line extraction.
  }

  const lines = cleaned
    .split(/\r?\n/)
    .map((line) => line.trimEnd())
    .filter((line) => line.trim().length > 0);
  for (let idx = lines.length - 1; idx >= 0; idx -= 1) {
    const candidateStart = lines[idx].trimStart();
    if (!(candidateStart.startsWith('{') || candidateStart.startsWith('['))) {
      continue;
    }
    const candidate = lines.slice(idx).join('\n');
    try {
      return JSON.parse(candidate);
    } catch {
      // Keep searching upward for a valid JSON block.
    }
  }

  const stderrSnippet = stderr.trim();
  const stdoutSnippet =
    cleaned.length > 500 ? `${cleaned.slice(0, 500)}…` : cleaned;
  throw new Error(
    `Unable to locate JSON payload. stdout: ${stdoutSnippet}${
      stderrSnippet ? ` | stderr: ${stderrSnippet}` : ''
    }`
  );
}

async function searchExa(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(searchSchema, args as Record<string, unknown>);
  if (!payload.candidateType) {
    payload.candidateType = 'event';
  }
  const overridesPath = payload.overrides ? await writeTempJson(payload.overrides) : null;
  const cliArgs = ['search-exa', '--query', payload.query, '--candidate-type', payload.candidateType];
  if (payload.runId) {
    cliArgs.push('--run-id', payload.runId);
  }
  if (payload.stage) {
    cliArgs.push('--stage', payload.stage);
  }
  if (overridesPath) {
    cliArgs.push('--overrides', overridesPath);
  }
  return runPythonCli(cliArgs);
}

async function searchExaBatch(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(searchBatchSchema, args as Record<string, unknown>);
  const normalizedQueries = payload.queries.map((query) => ({
    ...query,
    candidateType: query.candidateType ?? 'event',
  }));
  const queriesPath = await writeTempJson(normalizedQueries);
  const overridesPath = payload.overrides ? await writeTempJson(payload.overrides) : null;
  const cliArgs = ['search-exa-batch', '--queries', queriesPath];
  if (payload.runId) {
    cliArgs.push('--run-id', payload.runId);
  }
  if (overridesPath) {
    cliArgs.push('--overrides', overridesPath);
  }
  return runPythonCli(cliArgs);
}

async function buildSearchPlan(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(buildSearchPlanSchema, args as Record<string, unknown>);
  const resolved = resolveBuildSearchPlanPayload(payload as BuildSearchPlanPayload);
  if (isRecord(resolved.pageMetadata)) {
    lastPageMetadata = resolved.pageMetadata;
  }
  if (isRecord(resolved.visionResult)) {
    lastVisionResult = resolved.visionResult;
  }
  const metadataPath = await writeTempJson(resolved.pageMetadata);
  const cliArgs = ['build-search-plan', '--metadata', metadataPath];
  if (resolved.visionResult) {
    cliArgs.push('--vision-result', await writeTempJson(resolved.visionResult));
  }
  if (payload.locationHint) {
    cliArgs.push('--location-hint', payload.locationHint);
  }
  if (payload.extraContext) {
    cliArgs.push('--extra-context', payload.extraContext);
  }
  const result = await runPythonCli(cliArgs);
  if (isRecord(result) && isRecord(result.context)) {
    lastSearchPlanContext = result.context;
  }
  return result;
}

async function rankCandidates(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(rankSchema, args as Record<string, unknown>);
  if (!payload.candidateType) {
    payload.candidateType = 'event';
  }
  const contextPath = await writeTempJson(payload.context);
  const candidatesPath = await writeTempJson(payload.candidates);
  const cliArgs = [
    'rank-candidates',
    '--context',
    contextPath,
    '--candidates',
    candidatesPath,
    '--candidate-type',
    payload.candidateType,
  ];
  const result = await runPythonCli(cliArgs);
  if (Array.isArray(result)) {
    const candidateType = payload.candidateType as CandidateTypeValue;
    lastRankedCandidates = {
      ...(lastRankedCandidates ?? {}),
      [candidateType]: result as Record<string, unknown>[],
    };
  }
  return result;
}

async function rankCandidatesBatch(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(rankBatchSchema, args as Record<string, unknown>);
  const context = resolveRankBatchContext(payload as { context?: unknown });
  const candidates = {
    event: Array.isArray(payload.candidates?.event) ? payload.candidates.event : [],
    ticketing: Array.isArray(payload.candidates?.ticketing)
      ? payload.candidates.ticketing
      : [],
    entity: Array.isArray(payload.candidates?.entity) ? payload.candidates.entity : [],
  };
  const contextPath = await writeTempJson(context);
  const candidatesPath = await writeTempJson(candidates);
  const cliArgs = [
    'rank-candidates-batch',
    '--context',
    contextPath,
    '--candidates',
    candidatesPath,
  ];
  const result = await runPythonCli(cliArgs);
  if (isRecord(result) && isRecord(result.ranked)) {
    lastRankedCandidates = {
      event: Array.isArray(result.ranked.event) ? result.ranked.event : [],
      ticketing: Array.isArray(result.ranked.ticketing) ? result.ranked.ticketing : [],
      entity: Array.isArray(result.ranked.entity) ? result.ranked.entity : [],
    };
  }
  return result;
}

async function buildInputs(args: unknown): Promise<unknown> {
  const normalizedArgs = normalizeBuildInputsArgs(
    args && typeof args === 'object' ? (args as Record<string, unknown>) : {}
  );
  const payload = parseWithSchema(buildInputsSchema, normalizedArgs);
  const context =
    payload.context && typeof payload.context === 'object' ? payload.context : {};
  const contextPath = await writeTempJson(context);
  const cliArgs = ['assemble-ingestion-metadata', '--context', contextPath];
  if (payload.eventCandidate) {
    cliArgs.push('--event', await writeTempJson(payload.eventCandidate));
  }
  if (payload.ticketingCandidate) {
    cliArgs.push('--ticketing', await writeTempJson(payload.ticketingCandidate));
  }
  if (payload.entityCandidates && payload.entityCandidates.length > 0) {
    cliArgs.push('--entities', await writeTempJson(payload.entityCandidates));
  }
  const candidateUrls = collectCandidateUrls(
    payload.eventCandidate ? [payload.eventCandidate] : undefined,
    payload.ticketingCandidate ? [payload.ticketingCandidate] : undefined,
    payload.entityCandidates,
    lastRankedCandidates?.event,
    lastRankedCandidates?.ticketing,
    lastRankedCandidates?.entity
  );
  if (candidateUrls.length > 0) {
    cliArgs.push('--candidate-urls', await writeTempJson(candidateUrls));
  }
  return runPythonCli(cliArgs);
}

function coerceStringArray(value: unknown): string[] | undefined {
  if (!value) return undefined;
  if (Array.isArray(value)) {
    const items = value
      .map((item) => (typeof item === 'string' ? item.trim() : String(item)))
      .filter((item) => item.length > 0);
    return items.length > 0 ? items : undefined;
  }
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed ? [trimmed] : undefined;
  }
  return undefined;
}

function coerceString(value: unknown): string | undefined {
  if (!value) return undefined;
  if (typeof value === 'string') {
    const trimmed = value.trim();
    return trimmed ? trimmed : undefined;
  }
  return String(value);
}

function normalizeIngestionMetadataArgs(
  args: Record<string, unknown>
): Record<string, unknown> {
  return {
    user_provided_urls:
      coerceStringArray(args.userProvidedUrls) ?? coerceStringArray(args.user_provided_urls),
    location_hint: coerceString(args.locationHint) ?? coerceString(args.location_hint),
    venue_place_id: coerceString(args.venuePlaceId) ?? coerceString(args.venue_place_id),
    extra_context: coerceString(args.extraContext) ?? coerceString(args.extra_context),
    ticketing_url: coerceString(args.ticketingUrl) ?? coerceString(args.ticketing_url),
  };
}

async function validateInputs(args: unknown): Promise<unknown> {
  const parsed = parseWithSchema(
    validateInputsSchema,
    (args && typeof args === 'object' ? (args as Record<string, unknown>) : {}) as Record<
      string,
      unknown
    >
  );
  const payload = normalizeIngestionMetadataArgs(parsed as Record<string, unknown>);
  const payloadPath = await writeTempJson(payload);
  const cliArgs = ['validate-inputs', '--payload', payloadPath];
  return runPythonCli(cliArgs);
}

async function scrapeWebsites(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(scrapeSchema, args as Record<string, unknown>);
  const urlsPath = await writeTempJson(payload.urls);
  const cliArgs = ['scrape-websites', '--urls', urlsPath];
  if (payload.posterText) {
    cliArgs.push('--poster-text', payload.posterText);
  }
  if (payload.runId) {
    cliArgs.push('--run-id', payload.runId);
  }
  if (payload.stage) {
    cliArgs.push('--stage', payload.stage);
  }
  if (payload.mode) {
    cliArgs.push('--mode', payload.mode);
  }
  return runPythonCli(cliArgs);
}

async function updateContext(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(updateContextSchema, args as Record<string, unknown>);
  const payloadPath = await writeTempJson(payload.payload);
  const cliArgs = ['update-context', '--payload', payloadPath];
  return runPythonCli(cliArgs);
}

async function prepareMedia(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(prepareMediaSchema, args as Record<string, unknown>);
  const cliArgs = ['prepare-media', '--file-path', payload.filePath];
  if (payload.filename) {
    cliArgs.push('--filename', payload.filename);
  }
  if (payload.contentType) {
    cliArgs.push('--content-type', payload.contentType);
  }
  if (payload.mediaType) {
    cliArgs.push('--media-type', payload.mediaType);
  }
  if (payload.transcode) {
    cliArgs.push('--transcode');
  }
  if (payload.extractPosterFrame) {
    cliArgs.push('--extract-poster-frame');
  }
  return runPythonCli(cliArgs);
}

async function embedMedia(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(embedMediaSchema, args as Record<string, unknown>);
  const cliArgs = ['embed-media', '--file-path', payload.filePath];
  if (payload.minSimilarity !== undefined) {
    cliArgs.push('--min-similarity', String(payload.minSimilarity));
  }
  if (payload.topN) {
    cliArgs.push('--top-n', String(payload.topN));
  }
  if (process.env.RUN_ID) {
    cliArgs.push('--run-id', process.env.RUN_ID);
  }
  return runPythonCli(cliArgs);
}

async function stageMedia(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(stageMediaSchema, args as Record<string, unknown>);
  const cliArgs = ['stage-media', '--file-path', payload.filePath, '--run-id', payload.runId];
  if (payload.suffix) {
    cliArgs.push('--suffix', payload.suffix);
  }
  if (payload.previewPath) {
    cliArgs.push('--preview-path', payload.previewPath);
  }
  if (payload.previewSuffix) {
    cliArgs.push('--preview-suffix', payload.previewSuffix);
  }
  return runPythonCli(cliArgs);
}

async function checkDuplicates(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(checkDuplicatesSchema, args as Record<string, unknown>);
  const similarPath = await writeTempJson(payload.similarPosters);
  const cliArgs = [
    'check-duplicates',
    '--similar-posters',
    similarPath,
    '--min-similarity',
    String(payload.minSimilarity),
  ];
  return runPythonCli(cliArgs);
}

async function validateUrls(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(validateUrlsSchema, args as Record<string, unknown>);
  const urlsPath = await writeTempJson(payload.urls);
  const cliArgs = ['validate-urls', '--urls', urlsPath];
  return runPythonCli(cliArgs);
}

async function resolveVenue(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(resolveVenueSchema, args as Record<string, unknown>);
  const entitiesPath = await writeTempJson(payload.entities);
  const cliArgs = ['resolve-venue', '--entities', entitiesPath];
  if (payload.posterText) {
    cliArgs.push('--poster-text', payload.posterText);
  }
  if (payload.locationHint) {
    cliArgs.push('--location-hint', payload.locationHint);
  }
  if (payload.userUrls && payload.userUrls.length > 0) {
    cliArgs.push('--user-urls', await writeTempJson(payload.userUrls));
  }
  if (payload.websiteUrl) {
    cliArgs.push('--website-url', payload.websiteUrl);
  }
  if (payload.ticketingUrl) {
    cliArgs.push('--ticketing-url', payload.ticketingUrl);
  }
  return runPythonCli(cliArgs);
}

async function rankEntities(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(rankEntitiesSchema, args as Record<string, unknown>);
  const entitiesPath = await writeTempJson(payload.entities);
  const cliArgs = ['rank-entities', '--entities', entitiesPath];
  if (payload.maxCount) {
    cliArgs.push('--max-count', String(payload.maxCount));
  }
  if (payload.eventTitle) {
    cliArgs.push('--event-title', payload.eventTitle);
  }
  if (payload.performers && payload.performers.length > 0) {
    cliArgs.push('--performers', await writeTempJson(payload.performers));
  }
  return runPythonCli(cliArgs);
}

async function moderateContent(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(moderateContentSchema, args as Record<string, unknown>);
  const visionPath = await writeTempJson(payload.visionResult);
  const cliArgs = ['moderate-content', '--vision', visionPath];
  return runPythonCli(cliArgs);
}

async function contextMatch(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(contextMatcherSchema, args as Record<string, unknown>);
  const contextPath = await writeTempText(payload.contextDocument);
  const entityPath = await writeTempJson(payload.entity);
  const candidatesPath = await writeTempJson(payload.candidates);
  const cliArgs = [
    'context-match',
    '--context-doc-file',
    contextPath,
    '--entity',
    entityPath,
    '--candidates',
    candidatesPath,
  ];
  if (payload.posterId) {
    cliArgs.push('--poster-id', payload.posterId);
  }
  return runPythonCli(cliArgs);
}

async function compilePulse(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(compilePulseSchema, args as Record<string, unknown>);
  const contextPath = await writeTempText(payload.contextDocument);
  const cliArgs = ['compile-pulse', '--context-doc-file', contextPath];
  if (payload.verifierGuidance) {
    const guidancePath = await writeTempText(payload.verifierGuidance);
    cliArgs.push('--verifier-guidance-file', guidancePath);
  }
  if (payload.maxTokens) {
    cliArgs.push('--max-tokens', String(payload.maxTokens));
  }
  if (payload.runId) {
    cliArgs.push('--run-id', payload.runId);
  }
  return runPythonCli(cliArgs);
}

async function validatePulse(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(validatePulseSchema, args as Record<string, unknown>);
  const scriptPath = await writeTempText(payload.script);
  const cliArgs = ['validate-pulse', '--script-file', scriptPath];
  if (payload.region) {
    cliArgs.push('--region', payload.region);
  }
  return runPythonCli(cliArgs);
}

async function enrichProvider(
  provider: string,
  args: unknown
): Promise<unknown> {
  const payload = parseWithSchema(enrichProviderSchema, args as Record<string, unknown>);
  const entitiesPath = await writeTempJson(payload.entities);
  const cliArgs = [
    'enrich-provider',
    '--provider',
    provider,
    '--entities',
    entitiesPath,
  ];
  if (payload.region) {
    cliArgs.push('--region', payload.region);
  }
  if (payload.locationHint) {
    cliArgs.push('--location-hint', payload.locationHint);
  }
  if (payload.userUrls && payload.userUrls.length > 0) {
    cliArgs.push('--user-urls', await writeTempJson(payload.userUrls));
  }
  if (payload.searchContext) {
    cliArgs.push('--search-context', payload.searchContext);
  }
  if (payload.runId) {
    cliArgs.push('--run-id', payload.runId);
  }
  if (payload.force) {
    cliArgs.push('--force');
  }
  return runPythonCli(cliArgs);
}

async function getExistingEventTypes(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(
    getExistingEventTypesSchema,
    args as Record<string, unknown>
  );
  const cliArgs: string[] = [];
  if (payload.databaseUrl) {
    cliArgs.push('--database-url', payload.databaseUrl);
  }
  cliArgs.push('get-existing-event-types');
  return runPythonCli(cliArgs);
}


async function emitPreparedBundle(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(emitPreparedBundleSchema, args as Record<string, unknown>);
  return payload;
}

async function runVisionAnalyze(args: unknown): Promise<unknown> {
  const payload = parseWithSchema(visionAnalyzeSchema, args as Record<string, unknown>);
  const cliArgs = ['vision-analyze', '--image', payload.imagePath];
  if (payload.contextDoc) {
    cliArgs.push('--context-doc', payload.contextDoc);
  }
  if (payload.locationHint) {
    cliArgs.push('--location-hint', payload.locationHint);
  }
  const resolvedExtraContext =
    payload.extraContext ?? (lastPageMetadata ? buildMetadataExtraContext(lastPageMetadata) : undefined);
  if (resolvedExtraContext) {
    cliArgs.push('--extra-context', resolvedExtraContext);
  }
  if (payload.existingEventTypes && payload.existingEventTypes.length > 0) {
    cliArgs.push('--existing-event-types', payload.existingEventTypes.join(','));
  }
  if (payload.maxTokens) {
    cliArgs.push('--max-tokens', String(payload.maxTokens));
  }
  if (payload.posterId) {
    cliArgs.push('--poster-id', payload.posterId);
  }
  if (payload.runId) {
    cliArgs.push('--run-id', payload.runId);
  }
  if (payload.stage) {
    cliArgs.push('--stage', payload.stage);
  }
  const result = await runPythonCli(cliArgs);
  if (isRecord(result) && isRecord(result.vision_result)) {
    lastVisionResult = result.vision_result;
  }
  return result;
}

export const toolRegistry: Record<string, ToolDefinition> = {
  search_exa_batch: {
    name: 'search_exa_batch',
    description: 'Search Exa in parallel and return grouped candidates.',
    parameters: searchBatchSchemaJson,
    schema: searchBatchSchemaJson,
    execute: searchExaBatch,
  },
  search_exa: {
    name: 'search_exa',
    description: 'Search Exa and return candidate URLs with highlights.',
    parameters: searchSchemaJson,
    schema: searchSchemaJson,
    execute: searchExa,
  },
  build_search_plan: {
    name: 'build_search_plan',
    description: 'Build search context and query plan from metadata + vision output.',
    parameters: buildSearchPlanSchemaJson,
    schema: buildSearchPlanSchemaJson,
    execute: buildSearchPlan,
  },
  rank_candidates: {
    name: 'rank_candidates',
    description: 'Rank candidate URLs using context evidence.',
    parameters: rankSchemaJson,
    schema: rankSchemaJson,
    execute: rankCandidates,
  },
  rank_candidates_batch: {
    name: 'rank_candidates_batch',
    description: 'Rank grouped event/ticketing/entity candidates in one pass.',
    parameters: rankBatchSchemaJson,
    schema: rankBatchSchemaJson,
    execute: rankCandidatesBatch,
  },
  scrape_websites: {
    name: 'scrape_websites',
    description: 'Scrape a list of URLs for structured content.',
    parameters: scrapeSchemaJson,
    schema: scrapeSchemaJson,
    execute: scrapeWebsites,
  },
  update_context: {
    name: 'update_context',
    description: 'Build or update the context document from structured inputs.',
    parameters: updateContextSchemaJson,
    schema: updateContextSchemaJson,
    execute: updateContext,
  },
  prepare_media: {
    name: 'prepare_media',
    description: 'Validate and probe media from a local file path.',
    parameters: prepareMediaSchemaJson,
    schema: prepareMediaSchemaJson,
    execute: prepareMedia,
  },
  embed_media: {
    name: 'embed_media',
    description: 'Fetch embeddings and similarity matches for a media file.',
    parameters: embedMediaSchemaJson,
    schema: embedMediaSchemaJson,
    execute: embedMedia,
  },
  stage_media: {
    name: 'stage_media',
    description: 'Stage media in storage for Apply.',
    parameters: stageMediaSchemaJson,
    schema: stageMediaSchemaJson,
    execute: stageMedia,
  },
  check_duplicates: {
    name: 'check_duplicates',
    description: 'Select the best duplicate match from similarity results.',
    parameters: checkDuplicatesSchemaJson,
    schema: checkDuplicatesSchemaJson,
    execute: checkDuplicates,
  },
  validate_urls: {
    name: 'validate_urls',
    description: 'Validate and normalize a list of URLs.',
    parameters: validateUrlsSchemaJson,
    schema: validateUrlsSchemaJson,
    execute: validateUrls,
  },
  resolve_venue: {
    name: 'resolve_venue',
    description: 'Resolve a venue entity from extracted entities and fallbacks.',
    parameters: resolveVenueSchemaJson,
    schema: resolveVenueSchemaJson,
    execute: resolveVenue,
  },
  rank_entities: {
    name: 'rank_entities',
    description: 'Rank entities for enrichment.',
    parameters: rankEntitiesSchemaJson,
    schema: rankEntitiesSchemaJson,
    execute: rankEntities,
  },
  moderate_content: {
    name: 'moderate_content',
    description: 'Check moderation flags in a vision result.',
    parameters: moderateContentSchemaJson,
    schema: moderateContentSchemaJson,
    execute: moderateContent,
  },
  context_matcher_gate: {
    name: 'context_matcher_gate',
    description: 'Match provider candidates to the context document.',
    parameters: contextMatcherSchemaJson,
    schema: contextMatcherSchemaJson,
    execute: contextMatch,
  },
  compile_pulse: {
    name: 'compile_pulse',
    description: 'Compile Pulse Script from a context document.',
    parameters: compilePulseSchemaJson,
    schema: compilePulseSchemaJson,
    execute: compilePulse,
  },
  validate_pulse: {
    name: 'validate_pulse',
    description: 'Sanitize and validate a Pulse Script, extracting search_blob.',
    parameters: validatePulseSchemaJson,
    schema: validatePulseSchemaJson,
    execute: validatePulse,
  },
  spotify_enrich: {
    name: 'spotify_enrich',
    description: 'Enrich entities using Spotify provider.',
    parameters: enrichProviderSchemaJson,
    schema: enrichProviderSchemaJson,
    execute: (args) => enrichProvider('spotify', args),
  },
  soundcloud_enrich: {
    name: 'soundcloud_enrich',
    description: 'Enrich entities using SoundCloud provider.',
    parameters: enrichProviderSchemaJson,
    schema: enrichProviderSchemaJson,
    execute: (args) => enrichProvider('soundcloud', args),
  },
  instagram_enrich: {
    name: 'instagram_enrich',
    description: 'Enrich entities using Instagram provider.',
    parameters: enrichProviderSchemaJson,
    schema: enrichProviderSchemaJson,
    execute: (args) => enrichProvider('instagram', args),
  },
  event_platform_enrich: {
    name: 'event_platform_enrich',
    description: 'Enrich entities using event platform provider.',
    parameters: enrichProviderSchemaJson,
    schema: enrichProviderSchemaJson,
    execute: (args) => enrichProvider('event_platform', args),
  },
  website_metadata_enrich: {
    name: 'website_metadata_enrich',
    description: 'Enrich entities using website metadata provider.',
    parameters: enrichProviderSchemaJson,
    schema: enrichProviderSchemaJson,
    execute: (args) => enrichProvider('website_metadata', args),
  },
  wikipedia_enrich: {
    name: 'wikipedia_enrich',
    description: 'Enrich entities using Wikipedia provider.',
    parameters: enrichProviderSchemaJson,
    schema: enrichProviderSchemaJson,
    execute: (args) => enrichProvider('wikipedia', args),
  },
  get_existing_event_types: {
    name: 'get_existing_event_types',
    description: 'List known event types for vision prompt injection.',
    parameters: getExistingEventTypesSchemaJson,
    schema: getExistingEventTypesSchemaJson,
    execute: getExistingEventTypes,
  },
  emit_prepared_bundle: {
    name: 'emit_prepared_bundle',
    description: 'Emit the final prepared bundle payload for Apply.',
    parameters: emitPreparedBundleSchemaJson,
    schema: emitPreparedBundleSchemaJson,
    execute: emitPreparedBundle,
  },
  assemble_ingestion_metadata: {
    name: 'assemble_ingestion_metadata',
    description: 'Assemble ingestion metadata from context + selected candidates.',
    parameters: buildInputsSchemaJson,
    schema: buildInputsSchemaJson,
    execute: buildInputs,
  },
  validate_inputs: {
    name: 'validate_inputs',
    description: 'Validate ingestion metadata fields and URL safety constraints.',
    parameters: validateInputsSchemaJson,
    schema: validateInputsSchemaJson,
    execute: validateInputs,
  },
  vision_analyze: {
    name: 'vision_analyze',
    description: 'Run vision analysis on a poster image using the shared prompt template.',
    parameters: visionAnalyzeSchemaJson,
    schema: visionAnalyzeSchemaJson,
    execute: runVisionAnalyze,
  },
};

export const toolSchemas = {
  searchSchema,
  searchBatchSchema,
  buildSearchPlanSchema,
  rankSchema,
  rankBatchSchema,
  scrapeSchema,
  buildInputsSchema,
  validateInputsSchema,
  updateContextSchema,
  prepareMediaSchema,
  embedMediaSchema,
  stageMediaSchema,
  checkDuplicatesSchema,
  validateUrlsSchema,
  resolveVenueSchema,
  rankEntitiesSchema,
  moderateContentSchema,
  contextMatcherSchema,
  compilePulseSchema,
  validatePulseSchema,
  enrichProviderSchema,
  emitPreparedBundleSchema,
  visionAnalyzeSchema,
  getExistingEventTypesSchema,
};

export type { ToolDefinition };
