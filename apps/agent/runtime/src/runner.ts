import { promises as fs } from 'node:fs';
import { join } from 'node:path';
import { Agent } from '@mariozechner/pi-agent-core';
import { getModel } from '@mariozechner/pi-ai';
import { toolRegistry } from './tools/registry.js';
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

const repoRoot = process.env.LP_REPO_ROOT || process.cwd();
const DEFAULT_PROVIDER = 'openai-codex';
const DEFAULT_MODEL = 'gpt-5.2';
const DEFAULT_THINKING = 'low';
const ALLOWED_THINKING = new Set(['off', 'minimal', 'low', 'medium', 'high', 'xhigh']);
const LOG_PREFIX = 'STATUS:';
const MAX_LOG_LINE_LENGTH = 400;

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
  const path = join(repoRoot, 'apps', 'agent', 'prompts', 'agentic_input_instructions.txt');
  return fs.readFile(path, 'utf-8');
}

function normalizeThinking(value: string | undefined | null): string {
  if (!value) return DEFAULT_THINKING;
  const lowered = String(value).toLowerCase();
  return ALLOWED_THINKING.has(lowered) ? lowered : DEFAULT_THINKING;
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
  let latestInputs: unknown = null;
  const normalizedPath = join(runDir, 'pi_events.jsonl');
  const logPath = join(runDir, 'pi_log.jsonl');
  let writeChain: Promise<void> = Promise.resolve();
  let logBuffer = '';

  const recordTraceQuery = (candidateType: string | null | undefined, query: string) => {
    const key = candidateType || 'event';
    if (!trace.queries[key]) {
      trace.queries[key] = [];
    }
    trace.queries[key].push(query);
  };

  const tools = Object.values(toolRegistry).map((tool) => ({
    name: tool.name,
    description: tool.description,
    parameters: tool.parameters,
    execute: async (_toolCallId: string, input: unknown) => {
      try {
        const normalizedInput = normalizeToolInput(input) as Record<string, unknown>;
        if (tool.name === 'search_exa' && normalizedInput?.query) {
          recordTraceQuery(
            normalizedInput.candidateType as string | null | undefined,
            String(normalizedInput.query)
          );
        }
        if (tool.name === 'scrape_websites' && Array.isArray(normalizedInput?.urls)) {
          trace.scrape_urls = Array.from(
            new Set([...trace.scrape_urls, ...(normalizedInput.urls as string[])])
          );
        }
        const result = await tool.execute(normalizedInput);
        if (tool.name === 'build_inputs') {
          latestInputs = result;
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
        return formatToolResult(result);
      } catch (error) {
        const typedError = error as Error | undefined;
        const isValidation = typedError?.name === 'SchemaValidationError';
        const payload = {
          type: isValidation ? 'tool_validation_error' : 'tool_execution_error',
          tool: tool.name,
          error: String(typedError ?? error),
          timestamp: new Date().toISOString(),
        };
        writeChain = writeChain.then(() =>
          fs.appendFile(normalizedPath, `${JSON.stringify(payload)}\n`, 'utf-8')
        );
        throw error;
      }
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

  if (latestInputs) {
    await fs.writeFile(join(runDir, 'inputs.json'), JSON.stringify(latestInputs, null, 2), 'utf-8');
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
  const message = process.env.USER_MESSAGE || 'Process the poster.';
  if (!runId) {
    console.error('RUN_ID is required');
    process.exit(1);
  }
  runAgenticInput({ runId, userMessage: message })
    .then((result) => {
      console.log(JSON.stringify(result));
    })
    .catch((error) => {
      console.error(error);
      process.exit(1);
    });
}
