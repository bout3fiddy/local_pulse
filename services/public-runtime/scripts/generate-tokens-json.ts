import { readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { FRONTEND_SOURCE_DIR } from './scriptPaths';

const TOKENS_CSS = join(
  FRONTEND_SOURCE_DIR,
  'design-system',
  'tokens',
  'index.css',
);
const OUT_JSON = join(
  FRONTEND_SOURCE_DIR,
  'design-system',
  'tokens',
  'tokens.json',
);

// Only @theme tokens (custom properties on `@theme { ... }` ).
// Ignores @layer base, @import, and raw @layer scopes.
const TOKEN_DEF_REGEX = /(--[a-z][a-z0-9-]*)\s*:\s*([^;]+);/g;

type Token = { name: string; value: string; group: string };

// Ordered rules: the first matching prefix wins, so more-specific prefixes
// must precede their parents (e.g. `--color-ink-a` before `--color-`).
const GROUP_RULES: readonly [string, string][] = [
  ['--color-ink-a', 'color.ink-alpha'],
  ['--color-shadow-a', 'color.shadow-alpha'],
  ['--color-highlight-', 'color.white-highlight'],
  ['--color-overlay-', 'color.overlay-scrim'],
  ['--color-action-primary', 'color.action-primary'],
  ['--color-accent-', 'color.accent'],
  ['--color-bg-', 'color.background'],
  ['--color-fg-', 'color.foreground'],
  ['--color-tag-', 'color.tag'],
  ['--color-palette-', 'color.palette'],
  ['--color-input-', 'color.input'],
  ['--color-', 'color.semantic'],
  ['--gradient-', 'gradient'],
  ['--ring-', 'shadow.ring-inset'],
  ['--btn-shadow-', 'shadow.button'],
  ['--card-shadow-', 'shadow.card'],
  ['--modal-shadow', 'shadow.modal'],
  ['--skeuo-', 'shadow.skeuo'],
  ['--highlight-', 'shadow.highlight'],
  ['--inset-', 'shadow.inset'],
  ['--shadow-', 'shadow'],
  ['--focus-', 'focus'],
  ['--radius-', 'shape.radius'],
  ['--space-', 'shape.space'],
  ['--text-', 'typography.size'],
  ['--font-weight-', 'typography.weight'],
  ['--line-height-', 'typography.line-height'],
  ['--tracking-', 'typography.tracking'],
  ['--font-', 'typography.family'],
  ['--duration-', 'motion.duration'],
  ['--ease-', 'motion.easing'],
  ['--transition-', 'motion.transition'],
  ['--z-', 'layer.z-index'],
  ['--control-height-', 'layout.control'],
  ['--touch-target-', 'layout.control'],
  ['--icon-size-', 'layout.icon'],
  ['--layout-', 'layout.container'],
  ['--modal-', 'layout.surface-size'],
  ['--popover-', 'layout.surface-size'],
  ['--hero-', 'layout.hero'],
  ['--masonry-', 'layout.masonry'],
  ['--aspect-', 'layout.aspect'],
];

function tokenGroup(name: string): string {
  for (const [prefix, group] of GROUP_RULES) {
    if (name.startsWith(prefix)) return group;
  }
  return 'other';
}

function extractThemeBlock(source: string): string {
  // Tokens we publish live inside `@theme { ... }`. Other `@layer` or `@import`
  // blocks are ignored so downstream agents don't see compat shims.
  const marker = '@theme';
  const start = source.indexOf(marker);
  if (start === -1) return '';
  // Walk to the first `{` after the marker.
  let i = source.indexOf('{', start);
  if (i === -1) return '';
  let depth = 1;
  const bodyStart = i + 1;
  for (i = bodyStart; i < source.length; i += 1) {
    if (source[i] === '{') depth += 1;
    else if (source[i] === '}') {
      depth -= 1;
      if (depth === 0) return source.slice(bodyStart, i);
    }
  }
  return '';
}

async function main(): Promise<void> {
  const source = await readFile(TOKENS_CSS, 'utf8');
  const body = extractThemeBlock(source);
  if (!body) {
    console.error('Could not locate @theme block in tokens/index.css');
    process.exitCode = 1;
    return;
  }

  const tokens: Token[] = [];
  for (const match of body.matchAll(TOKEN_DEF_REGEX)) {
    const name = match[1];
    const value = match[2]?.replace(/\s+/g, ' ').trim();
    if (!name || !value) continue;
    tokens.push({ name, value, group: tokenGroup(name) });
  }

  // Group → list (stable, alphabetical by name).
  const byGroup: Record<string, Token[]> = {};
  for (const t of tokens) {
    (byGroup[t.group] ??= []).push(t);
  }
  for (const group of Object.keys(byGroup)) {
    byGroup[group].sort((a, b) => a.name.localeCompare(b.name));
  }

  const out = {
    generatedAt: new Date().toISOString(),
    canonicalSource: 'src/design-system/tokens/index.css (@theme block)',
    tokenCount: tokens.length,
    groupCount: Object.keys(byGroup).length,
    tokens: byGroup,
  };

  await writeFile(OUT_JSON, `${JSON.stringify(out, null, 2)}\n`, 'utf8');
  console.log(
    `Wrote ${tokens.length} tokens across ${Object.keys(byGroup).length} groups to ${OUT_JSON}`,
  );
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
