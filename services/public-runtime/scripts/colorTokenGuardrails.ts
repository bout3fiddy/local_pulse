import { readFile } from 'node:fs/promises';
import { extname } from 'node:path';
import { walkFiles } from './fsUtils';
import { FRONTEND_SOURCE_DIR, SHARED_DESIGN_SYSTEM_STYLES_DIR } from './scriptPaths';

const SCAN_EXTENSIONS = new Set(['.css', '.ts', '.tsx', '.js', '.jsx']);
const COLOR_USAGE_REGEX = /var\((--color-[a-z0-9-]+)(?:\s*,[^)]*)?\)/gi;
const COLOR_DEF_REGEX = /(--color-[a-z0-9-]+)\s*:/gi;

export type ColorTokenScanResult = {
  defined: Set<string>;
  used: Set<string>;
  missing: string[];
};

type ColorTokenScanConfig = {
  roots: string[];
};

function extractMatches(regex: RegExp, text: string): string[] {
  const matches: string[] = [];
  for (const match of text.matchAll(regex)) {
    if (match[1]) {
      matches.push(match[1]);
    }
  }
  return matches;
}

export async function scanColorTokens(
  config: Partial<ColorTokenScanConfig> = {},
): Promise<ColorTokenScanResult> {
  const roots = config.roots ?? [FRONTEND_SOURCE_DIR, SHARED_DESIGN_SYSTEM_STYLES_DIR];
  const files = (await Promise.all(roots.map((root) => walkFiles(root)))).flat();

  const defined = new Set<string>();
  const used = new Set<string>();

  for (const file of files) {
    const extension = extname(file);
    if (!SCAN_EXTENSIONS.has(extension)) {
      continue;
    }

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

  return { defined, used, missing };
}
