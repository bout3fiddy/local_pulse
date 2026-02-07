import { promises as fs } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { Agent } from '@mariozechner/pi-agent-core';
import { getModel } from '@mariozechner/pi-ai';
import { setDefaultSearchPlanInputs, toolRegistry } from './tools/registry.js';
import { normalizePiEvent } from './events/normalizer.js';
import { applyEventToStatus } from './events/state_machine.js';

type ToolResult = {
  content: Array<{ type: 'text'; text: string }>;
  details: unknown;
};

type Candidate = {
  url?: string;
  title?: string;
  domain?: string;
  score?: number;
  evidence?: {
    matched_fields?: string[];
    score_components?: Record<string, unknown>;
    confidence?: number;
    low_confidence?: boolean;
    notes?: string[];
    highlights?: string[];
  };
  highlights?: string[];
};

type Trace = {
  queries: Record<string, string[]>;
  selected: {
    event: Record<string, unknown> | null;
    ticketing: Record<string, unknown> | null;
    entities: Array<Record<string, unknown> | null>;
  };
  scrape_urls: string[];
  evidence_highlights: string[];
};

type RunResult = {
  status: string;
};

type ToolErrorClassification = {
  type: 'tool_validation_error' | 'tool_retryable_error' | 'tool_fatal_error';
  retryable: boolean;
  message: string;
  statusCode?: number;
  details?: unknown;
  reason?: string;
};

type ToolErrorPayload = {
  type: 'tool_validation_error' | 'tool_retry_exhausted';
  tool: string;
  retryable: boolean;
  retries: number;
  max_retries: number;
  message: string;
  status_code?: number;
  details?: unknown;
  received_args?: unknown;
  reason?: string;
};

type ToolExecutionResult =
  | { ok: true; result: unknown; retries: number }
  | { ok: false; error: ToolErrorPayload; retries: number };

type ToolDefinitionLike = {
  name: string;
  execute: (args: Record<string, unknown>) => Promise<unknown>;
};

const repoRoot = process.env.LP_REPO_ROOT || process.cwd();
const DEFAULT_PROVIDER = 'openai-codex';
const DEFAULT_MODEL = 'gpt-5.3-codex';
const DEFAULT_THINKING = 'off';
const ALLOWED_THINKING = new Set(['off', 'minimal', 'low', 'medium', 'high', 'xhigh']);
const LOG_PREFIX = 'STATUS:';
const MAX_LOG_LINE_LENGTH = 400;
const MAX_TOOL_RETRIES = 5;
const RETRY_BACKOFF_BASE_MS = 200;
const RETRY_BACKOFF_MAX_MS = 5000;
const RETRY_BACKOFF_JITTER = 0.2;
const RETRYABLE_STATUS_CODES = new Set([408, 429, 500, 502, 503, 504]);
const RETRYABLE_ERROR_SNIPPETS = [
  'HttpRequestError',
  'APIRequestError',
  'SpotifyRequestError',
  'SoundCloudRequestError',
];
const RETRYABLE_ERROR_PATTERNS = [
  /httpx\.RequestError/i,
  /httpx\.TimeoutException/i,
  /requests\.exceptions\.RequestException/i,
  /requests\.exceptions\.Timeout/i,
  /ETIMEDOUT/i,
  /ECONNRESET/i,
  /ECONNREFUSED/i,
];

function stringifyToolResult(result: unknown): string {
  try {
    return JSON.stringify(result);
  } catch {
    return String(result);
  }
}

export function formatToolResult(result: unknown): ToolResult {
  return {
    content: [{ type: 'text', text: stringifyToolResult(result) }],
    details: result ?? {},
  };
}

export function normalizeToolInput(input: unknown): unknown {
  if (typeof input !== 'string') {
    return input;
  }
  try {
    const parsed = JSON.parse(input) as Record<string, unknown>;
    if (parsed && typeof parsed === 'object') {
      return parsed;
    }
  } catch {
    // Fall through to error below.
  }
  throw new Error('Tool arguments must be a JSON object.');
}

async function ensureRunDir(runId: string): Promise<string> {
  const runDir = join(repoRoot, '.agentic_runs', runId);
  await fs.mkdir(runDir, { recursive: true });
  return runDir;
}

async function loadSystemPrompt(): Promise<string> {
  const override = process.env.PI_SYSTEM_PROMPT_PATH;
  if (override) {
    const resolvedPath = isAbsolute(override)
      ? override
      : join(repoRoot, override);
    return fs.readFile(resolvedPath, 'utf-8');
  }

  const basePath = join(
    repoRoot,
    'apps',
    'agent',
    'prompts',
    'system',
    'base.txt'
  );
  const schemaPath = join(
    repoRoot,
    'apps',
    'agent',
    'prompts',
    'system',
    'prepared_bundle_schema.txt'
  );

  const [base, schema] = await Promise.all([
    fs.readFile(basePath, 'utf-8'),
    fs.readFile(schemaPath, 'utf-8'),
  ]);
  const versionMatch = schema.match(/\"schema_version\"\\s*:\\s*\"([^\"]+)\"/);
  if (!versionMatch) {
    throw new Error('prepared_bundle_schema.txt is missing schema_version');
  }
  const version = versionMatch[1];
  return base
    .replaceAll('{{prepared_bundle_schema_version}}', version)
    .replace('{{prepared_bundle_schema}}', schema);
}

function normalizeThinking(value: string | undefined | null): string {
  if (!value) return DEFAULT_THINKING;
  const lowered = String(value).toLowerCase();
  return ALLOWED_THINKING.has(lowered) ? lowered : DEFAULT_THINKING;
}

function parseJsonPayload(value: string): unknown | null {
  if (!value) return null;
  try {
    return JSON.parse(value);
  } catch {
    return null;
  }
}

function extractStatusCode(message: string): number | null {
  if (!message) return null;
  const patterns = [/\bHTTP\s+(\d{3})\b/i, /\bstatus(?: code)?\s+(\d{3})\b/i];
  for (const pattern of patterns) {
    const match = message.match(pattern);
    if (match) {
      const parsed = Number.parseInt(match[1] ?? '', 10);
      return Number.isNaN(parsed) ? null : parsed;
    }
  }
  return null;
}

function extractInputsPayload(message: string): Record<string, unknown> | null {
  const start = message.indexOf('{');
  if (start < 0) return null;
  let depth = 0;
  let inString = false;
  let escape = false;
  for (let idx = start; idx < message.length; idx += 1) {
    const char = message[idx];
    if (inString) {
      if (escape) {
        escape = false;
        continue;
      }
      if (char === '\\\\') {
        escape = true;
        continue;
      }
      if (char === '"') {
        inString = false;
      }
      continue;
    }
    if (char === '"') {
      inString = true;
      continue;
    }
    if (char === '{') {
      depth += 1;
      continue;
    }
    if (char === '}') {
      depth -= 1;
      if (depth === 0) {
        const candidate = message.slice(start, idx + 1);
        try {
          const parsed = JSON.parse(candidate) as Record<string, unknown>;
          return parsed && typeof parsed === 'object' ? parsed : null;
        } catch {
          return null;
        }
      }
    }
  }
  return null;
}

function computeBackoffMs(attempt: number): number {
  if (attempt <= 0) return 0;
  const baseDelay = Math.min(RETRY_BACKOFF_BASE_MS * 2 ** (attempt - 1), RETRY_BACKOFF_MAX_MS);
  const jitter = baseDelay * RETRY_BACKOFF_JITTER * Math.random();
  return Math.round(baseDelay + jitter);
}

async function sleepMs(durationMs: number): Promise<void> {
  if (durationMs <= 0) return;
  await new Promise((resolve) => setTimeout(resolve, durationMs));
}

export function classifyToolError(error: unknown): ToolErrorClassification {
  const errorName =
    error instanceof Error
      ? error.name
      : typeof error === 'object' && error && 'name' in error
        ? String((error as { name?: unknown }).name)
        : undefined;
  const message =
    error instanceof Error
      ? error.message
      : typeof error === 'object' && error && 'message' in error
        ? String((error as { message?: unknown }).message)
        : String(error);
  const statusCode = extractStatusCode(message);

  if (errorName === 'SchemaValidationError') {
    return {
      type: 'tool_validation_error',
      retryable: false,
      message,
      statusCode,
      details: parseJsonPayload(message),
      reason: 'schema_error',
    };
  }

  if (/OpenRouterConfigurationError/i.test(message)) {
    return {
      type: 'tool_fatal_error',
      retryable: false,
      message,
      statusCode,
      reason: 'openrouter_config',
    };
  }

  if (
    statusCode !== null &&
    RETRYABLE_STATUS_CODES.has(statusCode) &&
    /HttpStatusError|HTTP\s+\d{3}|status(?: code)?\s+\d{3}/i.test(message)
  ) {
    return {
      type: 'tool_retryable_error',
      retryable: true,
      message,
      statusCode,
      reason: 'http_status',
    };
  }

  if (
    RETRYABLE_ERROR_SNIPPETS.some((snippet) => message.includes(snippet)) ||
    RETRYABLE_ERROR_PATTERNS.some((pattern) => pattern.test(message))
  ) {
    return {
      type: 'tool_retryable_error',
      retryable: true,
      message,
      statusCode,
      reason: 'transient_error',
    };
  }

  if (/OpenRouterAPIError|OpenRouter error/i.test(message)) {
    const isRetryable =
      (statusCode !== null && RETRYABLE_STATUS_CODES.has(statusCode)) ||
      /timeout|timed out|request failed|request timeout/i.test(message);
    if (isRetryable) {
      return {
        type: 'tool_retryable_error',
        retryable: true,
        message,
        statusCode,
        reason: 'openrouter_api',
      };
    }
  }

  return {
    type: 'tool_fatal_error',
    retryable: false,
    message,
    statusCode,
    reason: 'fatal',
  };
}

function extractHighlights(candidate: Candidate | null | undefined): string[] {
  if (!candidate) return [];
  const evidence = candidate.evidence;
  if (evidence?.highlights?.length) {
    return evidence.highlights.slice(0, 3);
  }
  if (candidate.highlights?.length) {
    return candidate.highlights.slice(0, 3);
  }
  return [];
}

function candidateTrace(candidate: Candidate | null | undefined): Record<string, unknown> | null {
  if (!candidate) return null;
  const evidence = candidate.evidence || {};
  return {
    url: candidate.url,
    title: candidate.title,
    domain: candidate.domain,
    score: candidate.score,
    evidence: {
      matched_fields: evidence.matched_fields || [],
      score_components: evidence.score_components || {},
      confidence: evidence.confidence ?? candidate.score,
      low_confidence: evidence.low_confidence ?? true,
      notes: evidence.notes || [],
      highlights: extractHighlights(candidate),
    },
  };
}

async function runAgenticInput({
  runId,
  userMessage,
}: {
  runId: string;
  userMessage: string;
}): Promise<RunResult> {
  if (!runId) {
    throw new Error('runId is required');
  }
  const inputsPayload = extractInputsPayload(userMessage);
  if (inputsPayload) {
    setDefaultSearchPlanInputs({
      pageMetadata:
        (inputsPayload.page_metadata as Record<string, unknown>) ??
        (inputsPayload.pageMetadata as Record<string, unknown>),
      visionResult:
        (inputsPayload.vision_result as Record<string, unknown>) ??
        (inputsPayload.visionResult as Record<string, unknown>) ??
        (inputsPayload.vision as Record<string, unknown>),
    });
  }
  const runDir = await ensureRunDir(runId);
  const systemPrompt = await loadSystemPrompt();
  const provider = process.env.PI_PROVIDER || DEFAULT_PROVIDER;
  const modelId = process.env.PI_MODEL || DEFAULT_MODEL;
  const thinkingLevel = normalizeThinking(process.env.PI_THINKING_LEVEL);
  let model = getModel(provider, modelId);
  if (!model) {
    const fallback =
      getModel(provider, 'moonshotai/kimi-k2-thinking') ||
      getModel(provider, 'moonshotai/kimi-k2') ||
      getModel(provider, 'openai/gpt-4o-mini');
    if (!fallback) {
      throw new Error(`No model configured for provider ${provider} (${modelId}).`);
    }
    model = {
      ...fallback,
      id: modelId,
      name: `OpenRouter: ${modelId}`,
      provider,
      baseUrl: 'https://openrouter.ai/api/v1',
      api: 'openai-completions',
    };
  }

  const trace: Trace = {
    queries: { event: [], ticketing: [], entity: [] },
    selected: { event: null, ticketing: null, entities: [] },
    scrape_urls: [],
    evidence_highlights: [],
  };
  const rawOutputToolName = process.env.PI_OUTPUT_TOOL || 'assemble_ingestion_metadata';
  const outputToolName =
    rawOutputToolName === 'build_inputs' ? 'assemble_ingestion_metadata' : rawOutputToolName;
  const outputFilename =
    process.env.PI_OUTPUT_FILE ||
    (outputToolName === 'assemble_ingestion_metadata' ? 'inputs.json' : 'outputs.json');
  let latestOutputs: unknown = null;
  const normalizedPath = join(runDir, 'pi_events.jsonl');
  const logPath = join(runDir, 'pi_log.jsonl');
  const toolOutputDir = join(runDir, 'tool_outputs');
  let writeChain: Promise<void> = Promise.resolve();
  let logBuffer = '';

  writeChain = writeChain.then(() => fs.mkdir(toolOutputDir, { recursive: true }));

  const recordTraceQuery = (candidateType: string | null | undefined, query: string) => {
    const key = candidateType || 'event';
    if (!trace.queries[key]) {
      trace.queries[key] = [];
    }
    trace.queries[key].push(query);
  };

  const recordToolEvent = (payload: Record<string, unknown>) => {
    writeChain = writeChain.then(() =>
      fs.appendFile(
        normalizedPath,
        `${JSON.stringify({ ...payload, timestamp: new Date().toISOString() })}\n`,
        'utf-8'
      )
    );
  };

  const redactSensitiveText = (value: string): string => {
    let sanitized = value;
    const patterns: RegExp[] = [
      /(api[_-]?key|access[_-]?token|token|secret|password)\s*[:=]\s*[^\s,;]+/gi,
      /Bearer\s+[A-Za-z0-9\-._~+/]+=*/gi,
    ];
    for (const pattern of patterns) {
      sanitized = sanitized.replace(pattern, (_match, label) =>
        label ? `${label}=[redacted]` : '[redacted]'
      );
    }
    return sanitized;
  };

  const sanitizeValue = (value: unknown, depth = 0): unknown => {
    if (typeof value === 'string') {
      return redactSensitiveText(value);
    }
    if (Array.isArray(value)) {
      return value.map((entry) => sanitizeValue(entry, depth + 1));
    }
    if (value && typeof value === 'object' && depth < 5) {
      const record = value as Record<string, unknown>;
      const next: Record<string, unknown> = {};
      Object.entries(record).forEach(([key, entry]) => {
        next[key] = sanitizeValue(entry, depth + 1);
      });
      return next;
    }
    return value;
  };

  const sanitizeToolError = (classification: ToolErrorClassification): ToolErrorClassification => ({
    ...classification,
    message: redactSensitiveText(classification.message),
    details: sanitizeValue(classification.details),
  });

  const recordToolOutput = (payload: Record<string, unknown>) => {
    const outputPath = join(toolOutputDir, `${payload.tool ?? 'tool'}.jsonl`);
    writeChain = writeChain.then(() =>
      fs.appendFile(outputPath, `${JSON.stringify(payload)}\n`, 'utf-8')
    );
  };

  const buildToolErrorPayload = (
    toolName: string,
    classification: ToolErrorClassification,
    input: Record<string, unknown>,
    retries: number,
    typeOverride?: ToolErrorPayload['type'],
    retryableOverride?: boolean
  ): ToolErrorPayload => ({
    type:
      typeOverride ??
      (classification.type === 'tool_validation_error'
        ? 'tool_validation_error'
        : 'tool_retry_exhausted'),
    tool: toolName,
    retryable: retryableOverride ?? classification.retryable,
    retries,
    max_retries: MAX_TOOL_RETRIES,
    message: classification.message,
    status_code: classification.statusCode,
    details: classification.details,
    received_args: input,
    reason: classification.reason,
  });

  const executeToolWithRetry = async (
    tool: ToolDefinitionLike,
    normalizedInput: Record<string, unknown>
  ): Promise<ToolExecutionResult> => {
    let retries = 0;
    while (true) {
      try {
        const result = await tool.execute(normalizedInput);
        return { ok: true, result, retries };
      } catch (error) {
        const classification = classifyToolError(error);
        const sanitized = sanitizeToolError(classification);
        if (classification.type === 'tool_validation_error') {
          recordToolEvent({
            type: 'tool_validation_error',
            tool: tool.name,
            error: sanitized.message,
            details: sanitized.details,
            retries,
            max_retries: MAX_TOOL_RETRIES,
            status_code: sanitized.statusCode,
            reason: sanitized.reason,
          });
          return {
            ok: false,
            error: buildToolErrorPayload(tool.name, sanitized, normalizedInput, retries),
            retries,
          };
        }

        if (!classification.retryable) {
          recordToolEvent({
            type: 'tool_execution_error',
            tool: tool.name,
            error: sanitized.message,
            retries,
            max_retries: MAX_TOOL_RETRIES,
            status_code: sanitized.statusCode,
            reason: sanitized.reason,
          });
          throw error;
        }

        if (retries >= MAX_TOOL_RETRIES) {
          recordToolEvent({
            type: 'tool_retry_exhausted',
            tool: tool.name,
            error: sanitized.message,
            retries,
            max_retries: MAX_TOOL_RETRIES,
            status_code: sanitized.statusCode,
            reason: sanitized.reason,
          });
          return {
            ok: false,
            error: buildToolErrorPayload(
              tool.name,
              sanitized,
              normalizedInput,
              retries,
              'tool_retry_exhausted',
              false
            ),
            retries,
          };
        }

        const nextRetry = retries + 1;
        const delayMs = computeBackoffMs(nextRetry);
        recordToolEvent({
          type: 'tool_retry',
          tool: tool.name,
          error: sanitized.message,
          retry: nextRetry,
          max_retries: MAX_TOOL_RETRIES,
          delay_ms: delayMs,
          status_code: sanitized.statusCode,
          reason: sanitized.reason,
        });
        await sleepMs(delayMs);
        retries = nextRetry;
      }
    }
  };

  const tools = Object.values(toolRegistry).map((tool) => ({
    name: tool.name,
    description: tool.description,
    parameters: tool.parameters,
    execute: async (_toolCallId: string, input: unknown) => {
      let normalizedInput: Record<string, unknown>;
      try {
        normalizedInput = normalizeToolInput(input) as Record<string, unknown>;
      } catch (error) {
        const classification = classifyToolError(error);
        const sanitized = sanitizeToolError(classification);
        recordToolEvent({
          type: 'tool_execution_error',
          tool: tool.name,
          error: sanitized.message,
          retries: 0,
          max_retries: MAX_TOOL_RETRIES,
          status_code: sanitized.statusCode,
          reason: sanitized.reason,
        });
        throw error;
      }

      if (tool.name === 'search_exa' && normalizedInput?.query) {
        recordTraceQuery(
          normalizedInput.candidateType as string | null | undefined,
          String(normalizedInput.query)
        );
      }
      if (tool.name === 'search_exa_batch' && Array.isArray(normalizedInput?.queries)) {
        for (const query of normalizedInput.queries as Array<Record<string, unknown>>) {
          recordTraceQuery(
            (query.candidateType as string | null | undefined) ||
              (query.candidate_type as string | null | undefined),
            String(query.query ?? '')
          );
        }
      }
      if (tool.name === 'scrape_websites' && Array.isArray(normalizedInput?.urls)) {
        trace.scrape_urls = Array.from(
          new Set([...trace.scrape_urls, ...(normalizedInput.urls as string[])])
        );
      }

      const toolResult = await executeToolWithRetry(tool, normalizedInput);

      const outputPayload = {
        type: 'tool_output',
        tool: tool.name,
        ok: toolResult.ok,
        retries: toolResult.retries,
        result: sanitizeValue(toolResult.ok ? toolResult.result : toolResult.error),
        timestamp: new Date().toISOString(),
      };
      recordToolOutput(outputPayload);

      if (tool.name === 'assemble_ingestion_metadata') {
        trace.selected = {
          event: candidateTrace((normalizedInput?.eventCandidate as Candidate) ?? null),
          ticketing: candidateTrace((normalizedInput?.ticketingCandidate as Candidate) ?? null),
          entities: ((normalizedInput?.entityCandidates as Candidate[]) || [])
            .map(candidateTrace)
            .filter(Boolean),
        };
        const highlights = [
          extractHighlights((normalizedInput?.eventCandidate as Candidate) ?? null),
          extractHighlights((normalizedInput?.ticketingCandidate as Candidate) ?? null),
          ...(((normalizedInput?.entityCandidates as Candidate[]) || []).map(extractHighlights)),
        ].flat();
        trace.evidence_highlights = highlights.filter(Boolean).slice(0, 6);
      }

      if (tool.name === outputToolName && toolResult.ok) {
        latestOutputs = toolResult.result;
        const orchestratorPayload = {
          output_tool: outputToolName,
          output: sanitizeValue(toolResult.result),
          timestamp: new Date().toISOString(),
        };
        writeChain = writeChain.then(() =>
          fs.writeFile(
            join(runDir, 'orchestrator_state.json'),
            JSON.stringify(orchestratorPayload, null, 2),
            'utf-8'
          )
        );
      }

      return formatToolResult(toolResult.ok ? toolResult.result : toolResult.error);
    },
  }));

  const codexToken = process.env.OPENAI_CODEX_ACCESS_TOKEN || process.env.CODEX_ACCESS_TOKEN;
  const getApiKey = (providerName: string) => {
    if (providerName === 'openai-codex') {
      return codexToken || undefined;
    }
    return undefined;
  };

  const agent = new Agent({
    initialState: {
      systemPrompt,
      model,
      thinkingLevel,
      tools,
    },
    getApiKey,
  });

  let status = 'queued';
  const emitLogLine = (line: string) => {
    const trimmed = line.trim();
    if (!trimmed.startsWith(LOG_PREFIX)) {
      return;
    }
    const safeLine = trimmed.slice(0, MAX_LOG_LINE_LENGTH);
    const payload = {
      type: 'agent_log_line',
      line: safeLine,
      timestamp: new Date().toISOString(),
    };
    writeChain = writeChain
      .then(() => fs.appendFile(logPath, `${JSON.stringify(payload)}\n`, 'utf-8'))
      .then(() =>
        fs.appendFile(
          normalizedPath,
          `${JSON.stringify({ ...payload, status })}\n`,
          'utf-8'
        )
      );
  };

  const flushLogBuffer = () => {
    if (!logBuffer) return;
    emitLogLine(logBuffer);
    logBuffer = '';
  };

  const handleLogDelta = (delta: unknown) => {
    if (typeof delta !== 'string' || !delta) return;
    logBuffer += delta;
    const parts = logBuffer.split(/\r?\n/);
    logBuffer = parts.pop() ?? '';
    for (const line of parts) {
      emitLogLine(line);
    }
  };

  const handleAssistantEvent = (normalized: Record<string, unknown> | null) => {
    const messageEvent = normalized?.payload?.assistantMessageEvent as
      | Record<string, unknown>
      | undefined;
    if (!messageEvent) return;
    if (messageEvent.type === 'text_delta') {
      handleLogDelta(messageEvent.delta);
    } else if (messageEvent.type === 'text_end') {
      flushLogBuffer();
    }
  };

  agent.subscribe((event: unknown) => {
    const normalized = normalizePiEvent(event);
    if (!normalized) {
      return;
    }
    status = applyEventToStatus(status, normalized);
    handleAssistantEvent(normalized as Record<string, unknown>);
    const payload = {
      ...normalized,
      status,
      timestamp: new Date().toISOString(),
    };
    if (normalized.sessionId) {
      writeChain = writeChain.then(() =>
        fs.writeFile(
          join(runDir, 'session.json'),
          JSON.stringify({ session_id: normalized.sessionId }, null, 2),
          'utf-8'
        )
      );
    }
    writeChain = writeChain.then(() =>
      fs.appendFile(normalizedPath, `${JSON.stringify(payload)}\n`, 'utf-8')
    );
  });

  await agent.prompt(userMessage);
  flushLogBuffer();
  await writeChain;

  if (latestOutputs) {
    await fs.writeFile(
      join(runDir, outputFilename),
      JSON.stringify(latestOutputs, null, 2),
      'utf-8'
    );
  } else {
    status = 'failed';
    const failurePayload = {
      status: 'failed',
      error_message: `Output tool ${outputToolName} was not called.`,
    };
    await fs.writeFile(
      join(runDir, outputFilename),
      JSON.stringify(failurePayload, null, 2),
      'utf-8'
    );
  }
  const hasTrace =
    trace.queries.event.length ||
    trace.queries.ticketing.length ||
    trace.queries.entity.length ||
    trace.scrape_urls.length;
  if (hasTrace) {
    await fs.writeFile(
      join(runDir, 'agentic_trace.json'),
      JSON.stringify(trace, null, 2),
      'utf-8'
    );
  }

  return { status };
}

export { runAgenticInput };

if (process.argv[1] === new URL(import.meta.url).pathname) {
  const runId = process.env.RUN_ID;
  const messagePath = process.env.USER_MESSAGE_PATH;
  const messageEnv = process.env.USER_MESSAGE;
  if (!runId) {
    console.error('RUN_ID is required');
    process.exit(1);
  }

  const loadMessage = async () => {
    if (messagePath) {
      try {
        const raw = await fs.readFile(messagePath, 'utf-8');
        if (raw.trim()) {
          return raw;
        }
      } catch {
        // Fall back to env or default.
      }
    }
    return messageEnv || 'Process the poster.';
  };

  loadMessage()
    .then((message) => runAgenticInput({ runId, userMessage: message }))
    .then((result) => {
      console.log(JSON.stringify(result));
    })
    .catch((error) => {
      console.error(error);
      process.exit(1);
    });
}
