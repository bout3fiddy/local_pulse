import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { repoRoot } from './repo_root.js';

export async function loadCompilerPrompt(): Promise<string> {
  const root = repoRoot();
  const path = join(root, 'apps', 'pipeline', 'enrichment', 'compiler', 'prompts', 'compiler_agent_prompt.md');
  return await readFile(path, 'utf8');
}

export async function loadVisionPromptTemplate(): Promise<string> {
  const root = repoRoot();
  const path = join(root, 'apps', 'pipeline', 'enrichment', 'prompts', 'vision_prompt_template.py');
  const src = await readFile(path, 'utf8');
  const m =
    src.match(/PROMPT_TEMPLATE\s*=\s*"""([\s\S]*?)"""/) ||
    src.match(/VISION_PROMPT_TEMPLATE\s*=\s*"""([\s\S]*?)"""/);
  if (!m) {
    throw new Error(`Could not parse prompt template from ${path}`);
  }
  return m[1];
}

export async function loadPromptVersion(): Promise<string> {
  // Keep prompt-version tagging consistent with VisionResultStorage defaults (v2.0)
  return 'v2.0';
}
