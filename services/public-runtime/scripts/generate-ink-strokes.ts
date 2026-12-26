/**
 * Generate the SVG masks behind the `--ink-*` tokens: rules, tab strokes, frame edges and icons.
 * One-shot: run after changing the pen or the strokes, commit the resulting SVGs.
 *
 *   cd services/public-runtime && bun run ink:generate
 */
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { inkStrokes } from './inkStrokes';
import { FRONTEND_SOURCE_DIR } from './scriptPaths';

const OUT_DIR = join(FRONTEND_SOURCE_DIR, 'design-system', 'assets', 'ink');

await mkdir(OUT_DIR, { recursive: true });
await Promise.all(Object.entries(inkStrokes()).map(([name, svg]) => writeFile(join(OUT_DIR, name), svg)));
