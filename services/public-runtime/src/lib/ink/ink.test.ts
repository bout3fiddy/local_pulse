import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { hash, wob } from './math';
import { INK_PALETTES } from './palette';
import { PAPER_TILE, toothAlpha } from './paper';
import { oval, smooth } from './pen';

const tokens = readFileSync(resolve(process.cwd(), 'src/design-system/tokens/index.css'), 'utf8');
const [darkTokens, lightTokens] = tokens.split("[data-theme='light'] {");
const token = (css: string, name: string) => new RegExp(`${name}:\\s*(#[0-9a-f]{6});`).exec(css)?.[1];

describe('ink', () => {
  it('draws on the same paper and with the same yellow as the page', () => {
    expect(INK_PALETTES.dark.paper).toBe(token(darkTokens, '--color-bg-primary'));
    expect(INK_PALETTES.light.paper).toBe(token(lightTokens, '--color-bg-primary'));
    expect(INK_PALETTES.dark.yel).toBe(token(darkTokens, '--color-signal'));
    expect(INK_PALETTES.light.yel).toBe(token(darkTokens, '--color-signal'));
  });

  it('wobbles the same way on every visit and stays in range', () => {
    for (let i = 0; i < 200; i++) {
      expect(hash(i)).toBe(hash(i));
      expect(Math.abs(wob(7, i / 3))).toBeLessThanOrEqual(1);
    }
  });

  it('keeps open strokes on their end points', () => {
    const line = smooth([[0, 0], [10, 4], [30, 0]]);
    expect(line[0]).toEqual([0, 0]);
    expect(line[line.length - 1]).toEqual([30, 0]);
    expect(oval(0, 0, 5)).toHaveLength(9);
  });

  it('leaves most of the paper untouched by its tooth', () => {
    const alphas = Array.from({ length: PAPER_TILE * PAPER_TILE }, (_, i) => toothAlpha(i));
    expect(Math.max(...alphas)).toBeLessThan(128);
    expect(alphas.filter((a) => a === 0).length / alphas.length).toBeGreaterThan(0.45);
  });
});
