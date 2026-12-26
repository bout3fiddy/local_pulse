import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { expandShortHex, parseColorTokenValues } from './colorTokenGuardrails';
import { FRONTEND_SOURCE_DIR } from './scriptPaths';

const CANONICAL_TOKENS_FILE = join(
  FRONTEND_SOURCE_DIR,
  'design-system',
  'tokens',
  'index.css',
);
const CRITICAL_TOKENS_FILE = join(
  FRONTEND_SOURCE_DIR,
  'design-system',
  'tokens',
  'critical.css',
);

type ParseResult = Map<string, string>;
type ParityIssue = {
  token: string;
  canonical: string | undefined;
  critical: string;
  kind: 'missing-in-canonical' | 'value-mismatch';
};

const FONT_TOKEN_REGEX = /(--font-display|--font-mono|--font-sans)\s*:\s*([^;]+);/g;

// Critical.css declares tokens without a `--color-` prefix, so we widen the
// shared parser to any custom property and invert its (value → names) result
// into (name → value).
function parseHexTokens(content: string): ParseResult {
  const out: ParseResult = new Map();
  const valueToTokens = parseColorTokenValues(content, /^--/);
  for (const [value, names] of valueToTokens) {
    for (const name of names) {
      out.set(name, expandShortHex(value));
    }
  }
  return out;
}

function parseFontTokens(content: string): ParseResult {
  const out: ParseResult = new Map();
  for (const match of content.matchAll(FONT_TOKEN_REGEX)) {
    const name = match[1];
    const value = match[2]?.trim();
    if (!name || !value) continue;
    out.set(name, value);
  }
  return out;
}

export async function checkCriticalParity(): Promise<ParityIssue[]> {
  const [canonicalRaw, criticalRaw] = await Promise.all([
    readFile(CANONICAL_TOKENS_FILE, 'utf8'),
    readFile(CRITICAL_TOKENS_FILE, 'utf8'),
  ]);

  const canonicalHex = parseHexTokens(canonicalRaw);
  const canonicalFonts = parseFontTokens(canonicalRaw);
  const criticalHex = parseHexTokens(criticalRaw);
  const criticalFonts = parseFontTokens(criticalRaw);

  const issues: ParityIssue[] = [];

  const compare = (critical: ParseResult, canonical: ParseResult): void => {
    for (const [name, critValue] of critical) {
      const canonValue = canonical.get(name);
      if (canonValue === undefined) {
        issues.push({
          token: name,
          canonical: undefined,
          critical: critValue,
          kind: 'missing-in-canonical',
        });
      } else if (canonValue !== critValue) {
        issues.push({
          token: name,
          canonical: canonValue,
          critical: critValue,
          kind: 'value-mismatch',
        });
      }
    }
  };

  compare(criticalHex, canonicalHex);
  compare(criticalFonts, canonicalFonts);

  return issues;
}
