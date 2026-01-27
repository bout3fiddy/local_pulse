import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { promises as fs } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { z } from 'zod';

const repoRoot = process.env.LP_REPO_ROOT || process.cwd();
const pythonBin = process.env.PYTHON_BIN || 'python';

const searchOverridesSchema = z.record(z.any()).optional();

const searchSchema = z.object({
  query: z.string().min(1),
  candidateType: z.enum(['event', 'ticketing', 'entity']).default('event'),
  overrides: searchOverridesSchema,
  runId: z.string().optional(),
  stage: z.string().optional(),
});

const rankSchema = z.object({
  context: z.record(z.any()),
  candidates: z.array(z.record(z.any())),
  candidateType: z.enum(['event', 'ticketing', 'entity']).default('event'),
});

const buildInputsSchema = z.object({
  context: z.record(z.any()),
  eventCandidate: z.record(z.any()).nullable().optional(),
  ticketingCandidate: z.record(z.any()).nullable().optional(),
  entityCandidates: z.array(z.record(z.any())).optional(),
});

const scrapeSchema = z.object({
  urls: z.array(z.string().url()).min(1),
  posterText: z.string().optional(),
  runId: z.string().optional(),
  stage: z.string().optional(),
});

const visionPromptSchema = z.object({
  contextDoc: z.string().optional(),
  locationHint: z.string().optional(),
  extraContext: z.string().optional(),
  existingEventTypes: z.array(z.string()).optional(),
  currentDate: z.string().optional(),
});

async function writeTempJson(payload) {
  const filename = `agentic-${randomUUID()}.json`;
  const filepath = join(tmpdir(), filename);
  await fs.writeFile(filepath, JSON.stringify(payload), 'utf-8');
  return filepath;
}

function runPythonCli(args) {
  return new Promise((resolve, reject) => {
    const child = spawn(pythonBin, ['-m', 'apps.agentic_gateway.cli', ...args], {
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

async function searchExa(args) {
  const payload = searchSchema.parse(args);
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

async function rankCandidates(args) {
  const payload = rankSchema.parse(args);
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

async function buildInputs(args) {
  const payload = buildInputsSchema.parse(args);
  const contextPath = await writeTempJson(payload.context);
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

async function scrapeWebsites(args) {
  const payload = scrapeSchema.parse(args);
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

async function buildVisionPrompt(args) {
  const payload = visionPromptSchema.parse(args);
  const cliArgs = ['vision-prompt'];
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
  if (payload.currentDate) {
    cliArgs.push('--current-date', payload.currentDate);
  }
  return runPythonCli(cliArgs);
}

export const toolRegistry = {
  search_exa: {
    name: 'search_exa',
    description: 'Search Exa and return candidate URLs with highlights.',
    schema: searchSchema,
    execute: searchExa,
  },
  rank_candidates: {
    name: 'rank_candidates',
    description: 'Rank search candidates with evidence scores.',
    schema: rankSchema,
    execute: rankCandidates,
  },
  scrape_websites: {
    name: 'scrape_websites',
    description: 'Scrape a list of URLs for structured content.',
    schema: scrapeSchema,
    execute: scrapeWebsites,
  },
  build_inputs: {
    name: 'build_inputs',
    description: 'Build /upload payload from context + selected candidates.',
    schema: buildInputsSchema,
    execute: buildInputs,
  },
  vision_prompt: {
    name: 'vision_prompt',
    description: 'Build the shared vision prompt template used by the static pipeline.',
    schema: visionPromptSchema,
    execute: buildVisionPrompt,
  },
};

export const toolSchemas = {
  searchSchema,
  rankSchema,
  scrapeSchema,
  buildInputsSchema,
  visionPromptSchema,
};
