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

// Drift detection — flags literals in consumer CSS that duplicate an existing
// token, for `src/design-system/styles/**` and `src/styles/**`. The tokens/
// directory is exempt; primitive .tsx files live in the Tailwind world.

export type DriftViolation = {
  file: string; // POSIX-relative path from project root
  line: number;
  column: number;
  rule:
    | 'hex-duplicates-token'
    | 'rgba-ink-alpha'
    | 'rgba-white-highlight'
    | 'rgba-action-primary'
    | 'rgba-shadow-alpha'
    | 'hardcoded-font-weight'
    | 'focus-outline-longhand'
    | 'hardcoded-border-radius';
  snippet: string;
  suggestion: string;
};

type DriftScanConfig = {
  tokensFile: string; // absolute path to tokens/index.css
  stylesDirs: string[]; // absolute paths to scan for drift
};

const DEFAULT_TOKENS_FILE = join(
  FRONTEND_SOURCE_DIR,
  'design-system',
  'tokens',
  'index.css',
);
const DEFAULT_STYLES_DIRS = [
  join(FRONTEND_SOURCE_DIR, 'design-system', 'styles'),
  join(FRONTEND_SOURCE_DIR, 'styles'),
];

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

// Exact-match alpha → token maps. Keys are normalised via `normaliseAlphaKey`
// below so `0.2`, `0.20`, and `0.200` all lookup the same entry. Fuzzy
// snapping (as with ink-alpha) would change pixel output, so these rules
// only fire on exact hits.
const WHITE_HIGHLIGHT_STEPS: Record<string, string> = {
  '0.15': '--color-highlight-15',
  '0.2': '--color-highlight-20',
  '0.28': '--color-highlight-28',
  '0.3': '--color-highlight-30',
  '0.4': '--color-highlight-40',
  '0.5': '--color-highlight-50',
  '0.6': '--color-highlight-60',
  '0.7': '--color-highlight-70',
  '0.72': '--color-highlight-72',
  '0.9': '--color-highlight-90',
};

const ACTION_PRIMARY_STEPS: Record<string, string> = {
  '0.04': '--color-action-primary-04',
  '0.06': '--color-action-primary-06',
  '0.08': '--color-action-primary-08',
  '0.1': '--color-action-primary-10',
  '0.15': '--color-action-primary-15',
  '0.2': '--color-action-primary-20',
  '0.25': '--color-action-primary-25',
  '0.3': '--color-action-primary-30',
};

const SHADOW_ALPHA_STEPS: Record<string, string> = {
  '0.05': '--color-shadow-a05',
  '0.06': '--color-shadow-a06',
  '0.08': '--color-shadow-a08',
  '0.1': '--color-shadow-a10',
  '0.12': '--color-shadow-a12',
  '0.15': '--color-shadow-a15',
  '0.18': '--color-shadow-a18',
  '0.2': '--color-shadow-a20',
  '0.25': '--color-shadow-a25',
};

function normaliseAlphaKey(raw: string): string {
  const n = parseFloat(raw);
  return Number.isFinite(n) ? n.toString() : raw;
}

// Border-radius px literals that duplicate an existing `--radius-*` token.
const BORDER_RADIUS_STEPS: Record<string, string> = {
  '4px': '--radius-xs',
  '6px': '--radius-sm',
  '8px': '--radius-sm-plus',
  '10px': '--radius-default',
  '12px': '--radius-md-plus',
  '16px': '--radius-lg',
  '20px': '--radius-xl',
};

export function expandShortHex(hex: string): string {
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

/**
 * Parse `--name: #hex;` definitions from a CSS source. `prefix` restricts the
 * token namespace (default matches `--color-*`; pass `/^--/` to accept any
 * custom property name). 8-digit hex values are dropped — their alpha
 * semantics don't compare against 6-digit token definitions.
 */
export function parseColorTokenValues(
  content: string,
  prefix: RegExp = /^--color-/,
): Map<string, string[]> {
  const valueToTokens = new Map<string, string[]>();
  const defRegex = /(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,8})\s*;/g;

  for (const match of content.matchAll(defRegex)) {
    const tokenName = match[1];
    const rawHex = match[2];
    if (!tokenName || !rawHex) continue;
    if (!prefix.test(tokenName)) continue;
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

type ExactRgbaScale = {
  rule: DriftViolation['rule'];
  regex: RegExp;
  rgbPrefix: string;
  steps: Record<string, string>;
};

// Compiled once at module load; each `lastIndex` is reset per file via matchAll.
const WHITE_HIGHLIGHT_SCALE: ExactRgbaScale = {
  rule: 'rgba-white-highlight',
  regex: /rgba\(\s*255\s*,\s*255\s*,\s*255\s*,\s*([0-9]*\.?[0-9]+)\s*\)/g,
  rgbPrefix: '255, 255, 255',
  steps: WHITE_HIGHLIGHT_STEPS,
};
const ACTION_PRIMARY_SCALE: ExactRgbaScale = {
  rule: 'rgba-action-primary',
  regex: /rgba\(\s*178\s*,\s*73\s*,\s*31\s*,\s*([0-9]*\.?[0-9]+)\s*\)/g,
  rgbPrefix: '178, 73, 31',
  steps: ACTION_PRIMARY_STEPS,
};
const SHADOW_ALPHA_SCALE: ExactRgbaScale = {
  rule: 'rgba-shadow-alpha',
  regex: /rgba\(\s*0\s*,\s*0\s*,\s*0\s*,\s*([0-9]*\.?[0-9]+)\s*\)/g,
  rgbPrefix: '0, 0, 0',
  steps: SHADOW_ALPHA_STEPS,
};

function scanExactRgbaScale(
  sourceLines: string[],
  strippedLines: string[],
  filePath: string,
  scale: ExactRgbaScale,
): DriftViolation[] {
  const violations: DriftViolation[] = [];
  for (let lineIdx = 0; lineIdx < strippedLines.length; lineIdx += 1) {
    const strippedLine = strippedLines[lineIdx];
    const sourceLine = sourceLines[lineIdx];
    if (hasIgnorePragma(sourceLines, lineIdx)) continue;
    for (const match of strippedLine.matchAll(scale.regex)) {
      const column = match.index ?? 0;
      const alphaStr = match[1] ?? '0';
      const token = scale.steps[normaliseAlphaKey(alphaStr)];
      if (!token) continue;
      violations.push({
        file: filePath,
        line: lineIdx + 1,
        column: column + 1,
        rule: scale.rule,
        snippet: sourceLine.trim(),
        suggestion: `Replace rgba(${scale.rgbPrefix}, ${alphaStr}) with var(${token})`,
      });
    }
  }
  return violations;
}

function scanFocusOutlineLonghand(
  sourceLines: string[],
  strippedLines: string[],
  filePath: string,
): DriftViolation[] {
  const violations: DriftViolation[] = [];
  // Flag the two-line longhand: `outline: 2px solid var(--color-focus-ring);`
  // Offset can be any value — we only care about the outline line itself.
  const outlineRegex =
    /outline\s*:\s*2px\s+solid\s+var\(--color-focus-ring\)\s*;/g;

  for (let lineIdx = 0; lineIdx < strippedLines.length; lineIdx += 1) {
    const strippedLine = strippedLines[lineIdx];
    const sourceLine = sourceLines[lineIdx];
    if (hasIgnorePragma(sourceLines, lineIdx)) continue;
    for (const match of strippedLine.matchAll(outlineRegex)) {
      const column = match.index ?? 0;
      violations.push({
        file: filePath,
        line: lineIdx + 1,
        column: column + 1,
        rule: 'focus-outline-longhand',
        snippet: sourceLine.trim(),
        suggestion:
          'Replace with `outline: var(--focus-outline);` (+ `outline-offset: var(--focus-outline-offset);` on the next line)',
      });
    }
  }

  return violations;
}

function scanBorderRadiusLiteral(
  sourceLines: string[],
  strippedLines: string[],
  filePath: string,
): DriftViolation[] {
  const violations: DriftViolation[] = [];
  // Match `border-radius: <px>;` only when the RHS is a single px literal
  // (no space-separated shorthands like `16px 16px 0 0`). Agents writing
  // per-corner shorthands should compose token values manually.
  const radiusRegex = /(?<![-\w])border-radius\s*:\s*(\d+px)\s*;/g;

  for (let lineIdx = 0; lineIdx < strippedLines.length; lineIdx += 1) {
    const strippedLine = strippedLines[lineIdx];
    const sourceLine = sourceLines[lineIdx];
    if (hasIgnorePragma(sourceLines, lineIdx)) continue;
    for (const match of strippedLine.matchAll(radiusRegex)) {
      const column = match.index ?? 0;
      const literal = match[1];
      const token = BORDER_RADIUS_STEPS[literal];
      if (!token) continue;
      // Don't fire inside --custom-property definitions.
      const left = strippedLine.slice(0, column);
      if (/--[a-z0-9-]*$/i.test(left)) continue;
      violations.push({
        file: filePath,
        line: lineIdx + 1,
        column: column + 1,
        rule: 'hardcoded-border-radius',
        snippet: sourceLine.trim(),
        suggestion: `Replace ${literal} with var(${token})`,
      });
    }
  }

  return violations;
}

export async function scanTokenDrift(
  config: Partial<DriftScanConfig> = {},
): Promise<DriftViolation[]> {
  const tokensFile = config.tokensFile ?? DEFAULT_TOKENS_FILE;
  const stylesDirs = config.stylesDirs ?? DEFAULT_STYLES_DIRS;

  const tokensContent = await readFile(tokensFile, 'utf8');
  const valueToTokens = parseColorTokenValues(tokensContent);

  const filesNested = await Promise.all(stylesDirs.map((d) => walkFiles(d)));
  const cssFiles = filesNested
    .flat()
    .filter((file) => extname(file) === '.css');

  const perFile = await Promise.all(
    cssFiles.map(async (file) => {
      const content = await readFile(file, 'utf8');
      const relPath = toPosixRelativePath(PROJECT_ROOT, file);
      const sourceLines = content.split('\n');
      const strippedLines = stripBlockComments(content).split('\n');
      return [
        ...scanHexDuplicates(sourceLines, strippedLines, relPath, valueToTokens),
        ...scanInkAlpha(sourceLines, strippedLines, relPath),
        ...scanFontWeight(sourceLines, strippedLines, relPath),
        ...scanExactRgbaScale(sourceLines, strippedLines, relPath, WHITE_HIGHLIGHT_SCALE),
        ...scanExactRgbaScale(sourceLines, strippedLines, relPath, ACTION_PRIMARY_SCALE),
        ...scanExactRgbaScale(sourceLines, strippedLines, relPath, SHADOW_ALPHA_SCALE),
        ...scanFocusOutlineLonghand(sourceLines, strippedLines, relPath),
        ...scanBorderRadiusLiteral(sourceLines, strippedLines, relPath),
      ];
    }),
  );

  return perFile.flat();
}
