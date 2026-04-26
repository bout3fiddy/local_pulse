import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const css = readFileSync(resolve(__dirname, '_event-page.css'), 'utf8');

describe('_event-page.css — multi-paragraph editor', () => {
  it('declares white-space: pre-wrap on .event-page-about-editor', () => {
    const block = /\.event-page-about-editor\s*\{([^}]*)\}/.exec(css);
    expect(block, '.event-page-about-editor rule is missing').not.toBeNull();
    expect(block![1]).toMatch(/white-space:\s*pre-wrap\b/);
  });

  it('overrides the .event-page-section-body p + p gap inside the about-editor', () => {
    const block = /\.event-page-about-editor p \+ p\s*\{([^}]*)\}/.exec(css);
    expect(block, 'about-editor p+p override is missing').not.toBeNull();
    const marginTop = /margin-top:\s*(\d+)px\b/.exec(block![1]);
    expect(marginTop, 'margin-top declaration is missing').not.toBeNull();
    expect(Number(marginTop![1])).toBeGreaterThan(14);
  });
});
