import { promises as fs } from 'node:fs';
import { join } from 'node:path';
import { prompt } from '@mariozechner/pi-ai';
import { toolRegistry } from './tools/registry.js';
import { normalizePiEvent } from './events/normalizer.js';
import { applyEventToStatus } from './events/state_machine.js';

const repoRoot = process.env.LP_REPO_ROOT || process.cwd();

async function ensureRunDir(runId) {
  const runDir = join(repoRoot, '.agentic_runs', runId);
  await fs.mkdir(runDir, { recursive: true });
  return runDir;
}

async function loadSystemPrompt() {
  const path = join(
    repoRoot,
    'apps',
    'agentic_gateway',
    'prompts',
    'agentic_input_instructions.txt'
  );
  return fs.readFile(path, 'utf-8');
}

async function runAgenticInput({ runId, userMessage }) {
  if (!runId) {
    throw new Error('runId is required');
  }
  const runDir = await ensureRunDir(runId);
  const systemPrompt = await loadSystemPrompt();

  const tools = Object.values(toolRegistry).map((tool) => ({
    name: tool.name,
    description: tool.description,
    schema: tool.schema,
    execute: async (input) => {
      try {
        return await tool.execute(input);
      } catch (error) {
        const isValidation = error?.name === 'ZodError';
        const payload = {
          type: isValidation ? 'tool_validation_error' : 'tool_execution_error',
          tool: tool.name,
          error: String(error),
          timestamp: new Date().toISOString(),
        };
        await fs.appendFile(normalizedPath, `${JSON.stringify(payload)}\\n`, 'utf-8');
        throw error;
      }
    },
  }));

  const context = {
    systemPrompt,
    messages: [],
    tools,
  };

  let status = 'queued';
  const normalizedPath = join(runDir, 'pi_events.jsonl');
  const stream = prompt({ role: 'user', content: userMessage }, context);

  for await (const event of stream) {
    const normalized = normalizePiEvent(event);
    if (!normalized) {
      continue;
    }
    status = applyEventToStatus(status, normalized);
    const payload = {
      ...normalized,
      status,
      timestamp: new Date().toISOString(),
    };
    if (normalized.sessionId) {
      await fs.writeFile(
        join(runDir, 'session.json'),
        JSON.stringify({ session_id: normalized.sessionId }, null, 2),
        'utf-8'
      );
    }
    await fs.appendFile(normalizedPath, `${JSON.stringify(payload)}\n`, 'utf-8');
  }

  return { status };
}

export { runAgenticInput };

if (process.argv[1] === new URL(import.meta.url).pathname) {
  const runId = process.env.RUN_ID;
  const message = process.env.USER_MESSAGE || 'Process the poster.';
  runAgenticInput({ runId, userMessage: message })
    .then((result) => {
      console.log(JSON.stringify(result));
    })
    .catch((error) => {
      console.error(error);
      process.exit(1);
    });
}
