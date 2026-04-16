import { readFile } from 'node:fs/promises';
import { extname, join } from 'node:path';
import { walkFiles, toPosixRelativePath } from './fsUtils';
import { FRONTEND_SOURCE_DIR, PROJECT_ROOT } from './scriptPaths';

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
  const roots = config.roots ?? [FRONTEND_SOURCE_DIR];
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

// ============================================================================
// DRIFT DETECTION — flags literals in design-system consumer CSS that
// duplicate an existing scale token, keeping the design system single-sourced.
//
// Scope: `src/design-system/styles/**/*.css` only. The tokens/ subdirectory
// is the source of truth (it holds the literals by definition), and primitive
// .tsx files live in the Tailwind world.
// ============================================================================

export type DriftViolation = {
  file: string; // POSIX-relative path from project root
  line: number;
  column: number;
  rule: 'hex-duplicates-token' | 'rgba-ink-alpha' | 'hardcoded-font-weight';
  snippet: string;
  suggestion: string;
};

type DriftScanConfig = {
  tokensFile: string; // absolute path to tokens/index.css
  stylesDir: string; // absolute path to design-system/styles directory
};

const DEFAULT_TOKENS_FILE = join(
  FRONTEND_SOURCE_DIR,
  'design-system',
  'tokens',
  'index.css',
);
const DEFAULT_STYLES_DIR = join(FRONTEND_SOURCE_DIR, 'design-system', 'styles');

const FONT_WEIGHT_TOKEN: Record<string, string> = {
  '400': 'var(--font-weight-regular)',
  '500': 'var(--font-weight-medium)',
  '600': 'var(--font-weight-semibold)',
  '700': 'var(--font-weight-bold)',
};

const INK_ALPHA_STEPS = [
  { alpha: 0.03, token: '--color-ink-a03' },
  { alpha: 0.05, token: '--color-ink-a05' },
  { alpha: 0.08, token: '--color-ink-a08' },
  { alpha: 0.12, token: '--color-ink-a12' },
  { alpha: 0.16, token: '--color-ink-a16' },
  { alpha: 0.24, token: '--color-ink-a24' },
  { alpha: 0.3, token: '--color-ink-a30' },
];

function expandShortHex(hex: string): string {
  const body = hex.startsWith('#') ? hex.slice(1) : hex;
  if (body.length === 3) {
    return `#${body
      .split('')
      .map((ch) => ch + ch)
      .join('')}`.toLowerCase();
  }
  if (body.length === 6) {
    return `#${body}`.toLowerCase();
  }
  return hex.toLowerCase();
}

function parseColorTokenValues(content: string): Map<string, string[]> {
  // Map: normalized hex value (#rrggbb, lowercase) → list of token names that use it.
  const valueToTokens = new Map<string, string[]>();
  const defRegex = /(--color-[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,8})\s*;/g;

  for (const match of content.matchAll(defRegex)) {
    const tokenName = match[1];
    const rawHex = match[2];
    if (!tokenName || !rawHex) continue;
    // Skip 8-digit hex (alpha variants) — different semantics from 6-digit.
    if (rawHex.length === 9) continue;
    const normalized = expandShortHex(rawHex);
    const existing = valueToTokens.get(normalized) ?? [];
    existing.push(tokenName);
    valueToTokens.set(normalized, existing);
  }

  return valueToTokens;
}

function nearestInkAlphaStep(alpha: number): string {
  let best = INK_ALPHA_STEPS[0];
  let bestDelta = Math.abs(alpha - best.alpha);
  for (const step of INK_ALPHA_STEPS) {
    const delta = Math.abs(alpha - step.alpha);
    if (delta < bestDelta) {
      best = step;
      bestDelta = delta;
    }
  }
  return best.token;
}

function isInsideVarFallback(line: string, matchIndex: number): boolean {
  // Heuristic: if a `var(` opens to the left of matchIndex on the same line
  // and the closing `)` appears after matchIndex, the match is inside a fallback.
  const left = line.slice(0, matchIndex);
  const lastVarOpen = left.lastIndexOf('var(');
  if (lastVarOpen === -1) return false;
  // Crude balance: count unclosed parens between var( and matchIndex.
  let depth = 0;
  for (let i = lastVarOpen + 4; i < matchIndex; i += 1) {
    if (left[i] === '(') depth += 1;
    else if (left[i] === ')') depth -= 1;
  }
  return depth >= 0 && line.indexOf(')', matchIndex) !== -1;
}

const IGNORE_PRAGMA = 'lint-tokens-ignore';

function hasIgnorePragma(sourceLines: string[], lineIdx: number): boolean {
  // Pragma can be on the same line (trailing comment) or on the line
  // immediately above the violation (lint-disable-next-line pattern).
  if (sourceLines[lineIdx].includes(IGNORE_PRAGMA)) return true;
  const prev = lineIdx > 0 ? sourceLines[lineIdx - 1] : '';
  return prev.includes(IGNORE_PRAGMA);
}

/**
 * Replace every `/* ... *​/` block comment body with equivalent-length
 * whitespace so hex / rgba / font-weight inside comments never match.
 * Preserves line breaks and column positions exactly — matches against the
 * returned string can still be reported against the original source.
 */
function stripBlockComments(source: string): string {
  const chars = source.split('');
  let inBlock = false;
  for (let i = 0; i < chars.length; i += 1) {
    if (!inBlock && chars[i] === '/' && chars[i + 1] === '*') {
      inBlock = true;
      chars[i] = ' ';
      chars[i + 1] = ' ';
      i += 1;
      continue;
    }
    if (inBlock) {
      if (chars[i] === '*' && chars[i + 1] === '/') {
        chars[i] = ' ';
        chars[i + 1] = ' ';
        inBlock = false;
        i += 1;
        continue;
      }
      if (chars[i] !== '\n') {
        chars[i] = ' ';
      }
    }
  }
  return chars.join('');
}

function scanHexDuplicates(
  sourceLines: string[],
  strippedLines: string[],
  filePath: string,
  valueToTokens: Map<string, string[]>,
): DriftViolation[] {
  const violations: DriftViolation[] = [];
  const hexRegex = /#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})(?![0-9a-fA-F])/g;

  for (let lineIdx = 0; lineIdx < strippedLines.length; lineIdx += 1) {
    const strippedLine = strippedLines[lineIdx];
    const sourceLine = sourceLines[lineIdx];
    if (hasIgnorePragma(sourceLines, lineIdx)) continue;
    for (const match of strippedLine.matchAll(hexRegex)) {
      const literal = match[0];
      const column = match.index ?? 0;
      if (isInsideVarFallback(strippedLine, column)) continue;
      const normalized = expandShortHex(literal);
      const tokens = valueToTokens.get(normalized);
      if (!tokens || tokens.length === 0) continue;
      const suggestion =
        tokens.length === 1
          ? `var(${tokens[0]})`
          : `var(${tokens[0]}) (also matches: ${tokens.slice(1).join(', ')})`;
      violations.push({
        file: filePath,
        line: lineIdx + 1,
        column: column + 1,
        rule: 'hex-duplicates-token',
        snippet: sourceLine.trim(),
        suggestion: `Replace ${literal} with ${suggestion}`,
      });
    }
  }

  return violations;
}

function scanInkAlpha(
  sourceLines: string[],
  strippedLines: string[],
  filePath: string,
): DriftViolation[] {
  const violations: DriftViolation[] = [];
  const rgbaRegex = /rgba\(\s*31\s*,\s*24\s*,\s*20\s*,\s*([0-9]*\.?[0-9]+)\s*\)/g;

  for (let lineIdx = 0; lineIdx < strippedLines.length; lineIdx += 1) {
    const strippedLine = strippedLines[lineIdx];
    const sourceLine = sourceLines[lineIdx];
    if (hasIgnorePragma(sourceLines, lineIdx)) continue;
    for (const match of strippedLine.matchAll(rgbaRegex)) {
      const column = match.index ?? 0;
      const alpha = parseFloat(match[1] ?? '0');
      const token = nearestInkAlphaStep(alpha);
      violations.push({
        file: filePath,
        line: lineIdx + 1,
        column: column + 1,
        rule: 'rgba-ink-alpha',
        snippet: sourceLine.trim(),
        suggestion: `Replace rgba(31, 24, 20, ${match[1]}) with var(${token})`,
      });
    }
  }

  return violations;
}

function scanFontWeight(
  sourceLines: string[],
  strippedLines: string[],
  filePath: string,
): DriftViolation[] {
  const violations: DriftViolation[] = [];
  // Match `font-weight: N` where N is 400/500/600/700 and the declaration is
  // NOT a custom property definition (--font-weight: 400 — skip those).
  const fwRegex = /(?<![-\w])font-weight\s*:\s*(400|500|600|700)\s*;/g;

  for (let lineIdx = 0; lineIdx < strippedLines.length; lineIdx += 1) {
    const strippedLine = strippedLines[lineIdx];
    const sourceLine = sourceLines[lineIdx];
    if (hasIgnorePragma(sourceLines, lineIdx)) continue;
    for (const match of strippedLine.matchAll(fwRegex)) {
      const column = match.index ?? 0;
      // Extra guard: skip if the line defines a CSS custom property
      // (e.g. inside a Hanko SDK block: `--font-weight: 400;`).
      const left = strippedLine.slice(0, column);
      if (/--[a-z0-9-]*$/i.test(left)) continue;
      const weight = match[1];
      const suggestion = FONT_WEIGHT_TOKEN[weight];
      violations.push({
        file: filePath,
        line: lineIdx + 1,
        column: column + 1,
        rule: 'hardcoded-font-weight',
        snippet: sourceLine.trim(),
        suggestion: `Replace font-weight: ${weight} with font-weight: ${suggestion}`,
      });
    }
  }

  return violations;
}

export async function scanTokenDrift(
  config: Partial<DriftScanConfig> = {},
): Promise<DriftViolation[]> {
  const tokensFile = config.tokensFile ?? DEFAULT_TOKENS_FILE;
  const stylesDir = config.stylesDir ?? DEFAULT_STYLES_DIR;

  const tokensContent = await readFile(tokensFile, 'utf8');
  const valueToTokens = parseColorTokenValues(tokensContent);

  const allFiles = await walkFiles(stylesDir);
  const cssFiles = allFiles.filter((file) => extname(file) === '.css');

  const violations: DriftViolation[] = [];

  for (const file of cssFiles) {
    const content = await readFile(file, 'utf8');
    const relPath = toPosixRelativePath(PROJECT_ROOT, file);
    const sourceLines = content.split('\n');
    const strippedLines = stripBlockComments(content).split('\n');
    violations.push(
      ...scanHexDuplicates(sourceLines, strippedLines, relPath, valueToTokens),
    );
    violations.push(...scanInkAlpha(sourceLines, strippedLines, relPath));
    violations.push(...scanFontWeight(sourceLines, strippedLines, relPath));
  }

  return violations;
}
