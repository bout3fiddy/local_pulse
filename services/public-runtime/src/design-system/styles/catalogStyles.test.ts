import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { VIGNETTES } from '@/lib/ink/vignettes';

const read = (path: string) => readFileSync(resolve(process.cwd(), 'src/design-system', path), 'utf8');

function listCssFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      out.push(...listCssFiles(full));
    } else if (entry.endsWith('.css')) {
      out.push(full);
    }
  }
  return out;
}

const pageCssFiles = () => [
  ...listCssFiles(resolve(process.cwd(), 'src/design-system/styles')),
  ...listCssFiles(resolve(process.cwd(), 'src/styles')),
];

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

  it('ships an Anybody face covering every font-weight token', () => {
    // A missing face silently falls back to a lighter one.
    const weights = [...read('tokens/index.css').matchAll(/--font-weight-\w+:\s*(\d+)/g)].map(
      (match) => Number(match[1]),
    );
    expect(weights.length).toBeGreaterThan(0);

    for (const file of ['tokens/fonts.css', 'tokens/critical.css']) {
      const ranges = read(file)
        .split('@font-face')
        .filter((block) => block.includes("font-family: 'Anybody'"))
        .map((block) => /font-weight:\s*(\d+)(?:\s+(\d+))?/.exec(block))
        .filter((match): match is RegExpExecArray => match !== null)
        .map((match) => [Number(match[1]), Number(match[2] ?? match[1])] as const);

      for (const weight of weights) {
        expect(
          ranges.some(([min, max]) => weight >= min && weight <= max),
          `${file} missing Anybody weight ${weight}`,
        ).toBe(true);
      }
    }
  });

  it('draws the active-city focus ring around the whole row', () => {
    const css = read('styles/views/_catalog.css');
    expect(css).toMatch(
      /\.catalog-active-city-link:focus-visible::after\s*\{[^}]*outline:\s*var\(--focus-outline\);/,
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

  it('declares Anybody in both fonts.css and critical.css', () => {
    for (const file of ['tokens/fonts.css', 'tokens/critical.css']) {
      const faces = read(file)
        .split('@font-face')
        .filter((block) => block.includes("font-family: 'Anybody'"));
      expect(faces.length, file).toBeGreaterThan(0);
      expect(faces.some((block) => /font-weight:\s*800/.test(block)), file).toBe(true);
    }
    expect(read('tokens/fonts.css')).toContain('Anybody-ExtraBold-ext.woff2');
    expect(read('tokens/critical.css')).toContain('__FONT:Anybody-ExtraBold__');
  });

  it('never uses --color-signal as a text colour outside the tonight band', () => {
    const violations: string[] = [];
    const blockRegex = /([^{}]+)\{([^{}]*)\}/g;
    const textColorSignalRegex = /(?<![-\w])color\s*:\s*[^;]*--color-signal/;

    for (const file of pageCssFiles()) {
      const css = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
      for (const match of css.matchAll(blockRegex)) {
        const selector = match[1]?.trim() ?? '';
        const body = match[2] ?? '';
        if (textColorSignalRegex.test(body) && !selector.includes('.catalog-tonight-')) {
          violations.push(`${file}: ${selector}`);
        }
      }
    }

    expect(violations).toEqual([]);
  });

  it('lays one continuous sheet of paper under every route', () => {
    const css = readFileSync(resolve(process.cwd(), 'src/styles/index.css'), 'utf8');
    expect(css).toMatch(/\.paper-ground\s*\{\s*background:\s*var\(--paper-grain\)/);
    // An opaque wrapper would cut a flat patch out of the grain.
    for (const [file, selector] of [
      ['styles/views/_catalog.css', 'catalog-page'],
      ['styles/views/_about.css', 'about-page'],
      ['styles/views/_legal.css', 'legal-page'],
      ['styles/components/_event-page.css', 'event-page'],
      ['styles/components/_event-page.css', 'event-page-empty'],
      ['styles/components/_page-content-shell.css', 'page-content-shell'],
    ]) {
      const block = new RegExp(`\\.${selector}\\s*\\{([^}]*)\\}`).exec(read(file))?.[1];
      expect(block, selector).toBeDefined();
      expect(block, selector).not.toMatch(/background/);
    }
  });

  it('keeps the emergent header reachable by keyboard and steady under the pointer', () => {
    const css = read('styles/components/_site-header.css');
    expect(css).toMatch(/\.site-header--emergent:has\(:focus-visible\)\s*\{\s*opacity:\s*1/);
    expect(css).toMatch(/\.site-header--emergent:hover\s*\{\s*opacity:\s*1/);
  });

  it('keeps the plain Today column until the ink has been drawn', () => {
    const css = read('styles/views/_catalog.css');
    expect(css).toMatch(/\.catalog-active-col-today\s*\{[^}]*background-color:\s*var\(--color-signal\)/);
    expect(css).toMatch(/\.catalog-active-ink\[data-inked\] ~ \* > \.catalog-active-col-today/);
  });

  it('repeats the hero geometry in critical.css', () => {
    const critical = read('tokens/critical.css');
    const canonical = read('styles/views/_catalog.css');
    for (const value of ['--lift: 12svh', '--shore: 30svh', 'height: 185svh', 'top: calc(var(--lift) * -1)']) {
      expect(canonical).toContain(value);
      expect(critical).toContain(value);
    }
  });

  it('has no text-transform: uppercase or linear-gradient in page CSS outside shimmers', () => {
    const violations: string[] = [];

    for (const file of pageCssFiles()) {
      const css = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
      if (/text-transform\s*:\s*uppercase/i.test(css)) {
        violations.push(`${file}: text-transform: uppercase`);
      }
      for (const match of css.matchAll(/linear-gradient\(/gi)) {
        const lineStart = css.lastIndexOf('\n', match.index) + 1;
        const lineEnd = css.indexOf('\n', match.index);
        const line = css.slice(lineStart, lineEnd === -1 ? css.length : lineEnd);
        if (!/shimmer/i.test(line)) {
          violations.push(`${file}: ${line.trim()}`);
        }
      }
    }

    expect(violations).toEqual([]);
  });

  it('keeps the selected dates yellow on hover', () => {
    const css = read('styles/views/_catalog.css');
    const hover = css.slice(css.indexOf('@media (hover: hover)'));
    // The yellow is a ::before wash; a hover tint on the row would show around its uneven edge.
    for (const row of ['catalog-calendar-shortcut', 'catalog-later-month-row']) {
      expect(hover).toContain(`.${row}:not(.${row}--active)`);
      expect(hover).not.toMatch(new RegExp(`\\.${row}(--active)?:hover`));
    }
    expect(read('styles/components/_ink.css')).toMatch(
      /\.catalog-calendar-shortcut--active,[^{}]*\)::before\s*\{[^}]*background-color:\s*var\(--color-signal\)/,
    );
  });

  it('puts dark text on every yellow wash', () => {
    const css = read('styles/components/_ink.css');
    expect(css).toMatch(
      /\.city-mobile-date-tab--active,[^{}]*\)\s*\{[^}]*color:\s*var\(--color-on-signal\)/,
    );
  });

  it('keeps the inked <hr> visible and the tonight band inside the viewport', () => {
    // Browsers clip an <hr> to its (zero-height) box, which hides a line drawn on its edge.
    expect(read('styles/views/_about.css')).toMatch(/overflow:\s*visible/);
    expect(read('styles/views/_catalog.css')).not.toContain('100vmax');
  });

  it('leaves room for ascenders and descenders inside masked titles', () => {
    // A mask cuts off everything outside the box, and these line boxes are tighter than the glyphs.
    const css = read('styles/components/_ink.css');
    const masked = /h1:is\(([^)]*)\)\s*\{\s*mask-image/.exec(css)?.[1];
    const padded = /h1:is\(([^)]*)\)\s*\{\s*padding-block:\s*0\.16em/.exec(css)?.[1];
    const names = (list = '') => list.split(',').map((name) => name.trim()).filter(Boolean);
    expect(names(masked).length).toBeGreaterThan(0);
    // `.event-page-title` brings its own padding.
    expect(names(masked).filter((name) => name !== '.event-page-title')).toEqual(names(padded));
    expect(read('styles/components/_event-page.css')).toMatch(
      /\.event-page-title\s*\{[^}]*padding/,
    );
  });

  it('keeps the week-row date no larger than its day name', () => {
    // The light date is 22px beside a 40px day heading; unscoped it dwarfs the 17px week rows.
    expect(read('styles/views/_catalog.css')).toMatch(
      /\.city-week-day-label \.city-stream-heading-light\s*\{\s*font-size:\s*inherit;/,
    );
  });

  it('keeps the tonight count on one line and rings the custom country switcher', () => {
    const css = read('styles/views/_catalog.css');
    expect(css).toMatch(/\.catalog-tonight-meta\s*\{[^}]*white-space:\s*nowrap/);
    expect(css).toMatch(
      /\.catalog-tonight-country-tab:focus-visible\s*\{\s*outline:\s*var\(--focus-outline\);/,
    );
    expect(css).toMatch(
      /\.catalog-tonight-country-btn:focus-visible\s*\{\s*outline:\s*var\(--focus-outline\);/,
    );
  });

  it('lifts the active-city focus ring above the next row', () => {
    expect(read('styles/views/_catalog.css')).toMatch(
      /\.catalog-active-city-link:focus-visible::after\s*\{[^}]*z-index:\s*1/,
    );
  });

  it('uses the border token for /dev table rules and spaces code from tutorial prose', () => {
    const css = readFileSync(resolve(process.cwd(), 'src/styles/_mcp-docs.css'), 'utf8');
    expect(css).toMatch(/\.mcp-doc-main table tr\s*\{\s*border-color:\s*var\(--color-border\);/);
    expect(css).toMatch(/\.mcp-tutorial-step-body\s*\{[^}]*gap:\s*0\.75rem/);
  });

  it('separates Nocturnal Dark page ink, Signal Yellow ink, and deep band backgrounds', () => {
    const tokens = read('tokens/index.css');
    expect(tokens).toMatch(/--color-bg-primary:\s*#121210;/);
    expect(tokens).toMatch(/--color-fg-primary:\s*#f4f4ef;/);
    expect(tokens).toMatch(/--color-on-signal:\s*#121210;/);
    expect(tokens).toMatch(/--color-band-bg:\s*#0a0a09;/);
    expect(tokens).toMatch(/\[data-theme='light'\]\s*\{[\s\S]*--color-bg-primary:\s*#f6f6f3;/);
    expect(tokens).toMatch(/\[data-theme='light'\]\s*\{[\s\S]*--color-fg-primary:\s*#181816;/);

    // Consumer CSS must use the separated semantic tokens instead of --color-hero-bg.
    const heroUsages: string[] = [];
    for (const file of pageCssFiles()) {
      const css = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
      if (css.includes('--color-hero-bg')) {
        heroUsages.push(file);
      }
    }
    expect(heroUsages).toEqual([]);
  });

  it('draws the hand-inked frames without covering a focus ring or taking a click', () => {
    const box = /\.ink-box::after\s*\{([^}]*)\}/.exec(read('styles/components/_ink.css'))?.[1];
    expect(box).toMatch(/pointer-events:\s*none/);
    expect(box).toContain('--ink-edge-across');
    expect(box).toContain('--ink-edge-down');
    // The input's own ring takes over from the frame, so there are never two outlines.
    expect(read('styles/views/_catalog.css')).toMatch(
      /\.catalog-jump-box:has\(\.catalog-jump-input:focus-visible\)::after\s*\{\s*content:\s*none/,
    );
  });

  it('keeps headroom for the cat above the sticky calendar', () => {
    const css = read('styles/views/_catalog.css');
    const top = Number(/\.city-calendar-col\s*\{[^}]*top:\s*(\d+)px/.exec(css)?.[1]);
    const width = Number(/\.city-calendar-cat\s*\{[^}]*width:\s*(\d+)px/.exec(css)?.[1]);
    expect(top).toBeGreaterThanOrEqual(Math.ceil((width * VIGNETTES.perch.height) / VIGNETTES.perch.width));
  });
});
