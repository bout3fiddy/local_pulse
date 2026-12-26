import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const read = (path: string) => readFileSync(resolve(process.cwd(), 'src/design-system', path), 'utf8');

describe('catalog styles', () => {
  it('declares the visibility helpers after every component display rule', () => {
    // Same specificity, so a later `display` would un-hide the element. That is how the
    // mobile "Free" checkbox ended up on desktop next to "Free entry only".
    const css = read('styles/views/_catalog.css');
    const helpersStart = css.indexOf('VISIBILITY HELPERS');
    expect(helpersStart).toBeGreaterThan(0);

    const helpers = css.slice(helpersStart);
    expect(helpers).toContain('.catalog-desktop-only');
    expect(helpers).toContain('.catalog-mobile-only');
    expect(helpers.match(/display:\s*[\w-]+/g)).toEqual(['display: none', 'display: none']);
  });

  it('ships a Chivo face for every font-weight token', () => {
    // A missing face silently falls back to a lighter one.
    const weights = [...read('tokens/index.css').matchAll(/--font-weight-\w+:\s*(\d+)/g)].map(
      (match) => match[1],
    );
    expect(weights.length).toBeGreaterThan(0);

    for (const file of ['tokens/fonts.css', 'tokens/critical.css']) {
      const faces = read(file)
        .split('@font-face')
        .filter((block) => block.includes("font-family: 'Chivo'"))
        .map((block) => /font-weight:\s*(\d+)/.exec(block)?.[1]);
      expect(faces, file).toEqual(expect.arrayContaining(weights));
    }
  });

  it('draws the active-city focus ring around the whole row', () => {
    const css = read('styles/views/_catalog.css');
    expect(css).toMatch(
      /\.catalog-active-city-link:focus-visible::after\s*\{\s*outline:\s*var\(--focus-outline\);/,
    );
  });

  it('keeps the highlighted quote author clear of the line above', () => {
    expect(read('styles/views/_about.css')).toMatch(/\.about-quote-card-meta\s*\{[^}]*\bgap:\s*4px/);
  });

  it('gives buttons and controls a visible keyboard focus ring in @layer base', () => {
    const css = readFileSync(resolve(process.cwd(), 'src/styles/index.css'), 'utf8');
    // Unlayered `outline: none` on button:focus-visible silently defeats every layered focus rule.
    expect(css).not.toMatch(/button:focus-visible[\s\S]*?outline:\s*none/);
    expect(css).toMatch(
      /@layer\s+base\s*\{[\s\S]*?:where\([^)]*button[^)]*\[role='button'\][^)]*\):focus-visible\s*\{[\s\S]*?outline:\s*var\(--focus-outline\);[\s\S]*?outline-offset:\s*var\(--focus-outline-offset\);/,
    );
  });
});
