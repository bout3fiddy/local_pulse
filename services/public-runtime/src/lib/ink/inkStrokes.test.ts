import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { inkStrokes } from '../../../scripts/inkStrokes';

describe('ink stroke masks', () => {
  it.each(Object.entries(inkStrokes()))('%s matches the pen (else run `bun run ink:generate`)', (name, svg) => {
    expect(readFileSync(resolve(process.cwd(), 'src/design-system/assets/ink', name), 'utf8')).toBe(svg);
  });
});
