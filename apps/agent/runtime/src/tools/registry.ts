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

const searchOverridesSchema = Type.Optional(Type.Record(Type.String(), Type.Any()));

const candidateTypeSchema = Type.Union([
  Type.Literal('event'),
  Type.Literal('ticketing'),
  Type.Literal('entity'),
]);

const candidateTypeValues = new Set<CandidateTypeValue>(['event', 'ticketing', 'entity']);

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

const buildInputsSchema = Type.Object({
  context: Type.Optional(Type.Record(Type.String(), Type.Any())),
  eventCandidate: Type.Optional(Type.Union([candidateSchema, Type.Null()])),
  ticketingCandidate: Type.Optional(Type.Union([candidateSchema, Type.Null()])),
  entityCandidates: Type.Optional(Type.Array(candidateSchema)),
});

const scrapeSchema = Type.Object({
  urls: Type.Array(Type.String(), { minItems: 1 }),
  posterText: Type.Optional(Type.String()),
  runId: Type.Optional(Type.String()),
  stage: Type.Optional(Type.String()),
});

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

const searchSchemaJson = searchSchema;
const searchBatchSchemaJson = searchBatchSchema;
const rankSchemaJson = rankSchema;
const buildInputsSchemaJson = buildInputsSchema;
const scrapeSchemaJson = scrapeSchema;
const visionAnalyzeSchemaJson = visionAnalyzeSchema;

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
        resolve(JSON.parse(stdout));
      } catch (err) {
        reject(new Error(`Failed to parse CLI JSON output: ${err}`));
      }
    });
  });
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
  return runPythonCli(cliArgs);
}

async function buildInputs(args: unknown): Promise<unknown> {
  const normalizedArgs = normalizeBuildInputsArgs(
    args && typeof args === 'object' ? (args as Record<string, unknown>) : {}
  );
  const payload = parseWithSchema(buildInputsSchema, normalizedArgs);
  const context =
    payload.context && typeof payload.context === 'object' ? payload.context : {};
  const contextPath = await writeTempJson(context);
  const cliArgs = ['build-inputs', '--context', contextPath];
  if (payload.eventCandidate) {
    cliArgs.push('--event', await writeTempJson(payload.eventCandidate));
  }
  if (payload.ticketingCandidate) {
    cliArgs.push('--ticketing', await writeTempJson(payload.ticketingCandidate));
  }
  if (payload.entityCandidates && payload.entityCandidates.length > 0) {
    cliArgs.push('--entities', await writeTempJson(payload.entityCandidates));
  }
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
  return runPythonCli(cliArgs);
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
  if (payload.extraContext) {
    cliArgs.push('--extra-context', payload.extraContext);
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
  return runPythonCli(cliArgs);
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
  scrape_websites: {
    name: 'scrape_websites',
    description: 'Scrape a list of URLs for structured content.',
    parameters: scrapeSchemaJson,
    schema: scrapeSchemaJson,
    execute: scrapeWebsites,
  },
  build_inputs: {
    name: 'build_inputs',
    description: 'Build /upload payload from context + selected candidates.',
    parameters: buildInputsSchemaJson,
    schema: buildInputsSchemaJson,
    execute: buildInputs,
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
  scrapeSchema,
  buildInputsSchema,
  visionAnalyzeSchema,
};

export type { ToolDefinition };
