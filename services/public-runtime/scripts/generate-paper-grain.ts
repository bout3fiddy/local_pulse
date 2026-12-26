/**
 * Generate the repeating paper-grain tiles used by `--paper-grain` and `--paper-tooth`.
 * One-shot: run after changing the tooth or the ink colours, commit the resulting PNGs.
 *
 *   cd services/public-runtime && bun run grain:generate
 */
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import sharp from 'sharp';
import { INK_PALETTES } from '../src/lib/ink/palette';
import { PAPER_TILE, toothAlpha } from '../src/lib/ink/paper';
import { FRONTEND_SOURCE_DIR } from './scriptPaths';

const OUT_DIR = join(FRONTEND_SOURCE_DIR, 'design-system', 'assets', 'paper');

async function writeTile(name: string, hex: string, alphaAt: (tooth: number) => number): Promise<void> {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const pixels = Buffer.alloc(PAPER_TILE * PAPER_TILE * 4);
  for (let i = 0; i < PAPER_TILE * PAPER_TILE; i++) {
    pixels.set([r, g, b, Math.round(alphaAt(toothAlpha(i)))], i * 4);
  }
  await sharp(pixels, { raw: { width: PAPER_TILE, height: PAPER_TILE, channels: 4 } })
    .png({ palette: true, compressionLevel: 9 })
    .toFile(join(OUT_DIR, `${name}.png`));
}

await mkdir(OUT_DIR, { recursive: true });
await Promise.all([
  writeTile('grain-dark', INK_PALETTES.dark.ink, (tooth) => tooth * 0.09),
  writeTile('grain-light', INK_PALETTES.light.ink, (tooth) => tooth * 0.12),
  // Mask for printed headings: opaque except where the ink skipped.
  writeTile('tooth-mask', '#000000', (tooth) => 255 - tooth * 0.6),
]);
