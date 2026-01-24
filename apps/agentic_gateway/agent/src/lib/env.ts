import { existsSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

type LoadEnvOptions = {
  override?: boolean;
};

function stripQuotes(value: string): { value: string; wasQuoted: boolean } {
  if (
    (value.startsWith('"') && value.endsWith('"')) ||
    (value.startsWith("'") && value.endsWith("'"))
  ) {
    return { value: value.slice(1, -1), wasQuoted: true };
  }
  return { value, wasQuoted: false };
}

function parseLine(line: string): { key: string; value: string } | null {
  let trimmed = line.trim();
  if (!trimmed || trimmed.startsWith('#')) return null;
  if (trimmed.startsWith('export ')) trimmed = trimmed.slice(7).trim();

  const eqIndex = trimmed.indexOf('=');
  if (eqIndex <= 0) return null;

  const key = trimmed.slice(0, eqIndex).trim();
  let rawValue = trimmed.slice(eqIndex + 1).trim();
  if (!key) return null;

  const { value, wasQuoted } = stripQuotes(rawValue);
  rawValue = value;

  if (!wasQuoted) {
    const commentIndex = rawValue.search(/\s+#/);
    if (commentIndex >= 0) rawValue = rawValue.slice(0, commentIndex).trim();
  }

  rawValue = rawValue.replace(/\\n/g, '\n').replace(/\\r/g, '\r');

  return { key, value: rawValue };
}

export async function loadEnvFile(path: string, opts: LoadEnvOptions = {}): Promise<void> {
  if (!existsSync(path)) return;
  const content = await readFile(path, 'utf8');
  const lines = content.split(/\r?\n/);
  for (const line of lines) {
    const parsed = parseLine(line);
    if (!parsed) continue;
    if (!opts.override && process.env[parsed.key] !== undefined) continue;
    process.env[parsed.key] = parsed.value;
  }
}

export async function loadRootEnv(root: string, opts: LoadEnvOptions = {}): Promise<void> {
  await loadEnvFile(join(root, '.env'), opts);
}
