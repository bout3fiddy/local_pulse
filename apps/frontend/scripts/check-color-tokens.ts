import { readdir, readFile, stat } from 'node:fs/promises';
import { extname, join } from 'node:path';

const SOURCE_DIR = join(process.cwd(), 'src');
const SCAN_EXTENSIONS = new Set(['.css', '.ts', '.tsx', '.js', '.jsx']);
const COLOR_USAGE_REGEX = /var\((--color-[a-z0-9-]+)(?:\s*,[^)]*)?\)/gi;
const COLOR_DEF_REGEX = /(--color-[a-z0-9-]+)\s*:/gi;

async function walk(dir: string): Promise<string[]> {
  const entries = await readdir(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    const fullPath = join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walk(fullPath)));
      continue;
    }
    if (entry.isFile()) {
      files.push(fullPath);
    }
  }
  return files;
}

function extractMatches(regex: RegExp, text: string): string[] {
  const matches: string[] = [];
  for (const match of text.matchAll(regex)) {
    if (match[1]) {
      matches.push(match[1]);
    }
  }
  return matches;
}

async function main() {
  const files = await walk(SOURCE_DIR);
  const defined = new Set<string>();
  const used = new Set<string>();

  for (const file of files) {
    const extension = extname(file);
    if (!SCAN_EXTENSIONS.has(extension)) continue;

    const content = await readFile(file, 'utf8');

    if (extension === '.css') {
      extractMatches(COLOR_DEF_REGEX, content).forEach((token) => {
        defined.add(token);
      });
    }

    extractMatches(COLOR_USAGE_REGEX, content).forEach((token) => {
      used.add(token);
    });
  }

  const missing = Array.from(used)
    .filter((token) => !defined.has(token))
    .sort();

  if (missing.length > 0) {
    console.error('Missing CSS color tokens:');
    missing.forEach((token) => console.error(`- ${token}`));
    process.exitCode = 1;
    return;
  }

  console.log('CSS color token check passed.');
}

main().catch((error) => {
  console.error('CSS color token check failed.');
  console.error(error);
  process.exitCode = 1;
});
