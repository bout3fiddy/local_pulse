import { describe, expect, it } from 'vitest';
import { LANDMARKS, landmarkFor } from './landmarks';

describe('landmarkFor', () => {
  it.each([
    ['utrecht', 'dom'],
    ['amsterdam', 'canalHouse'],
    ['rotterdam', 'erasmus'],
    ['london', 'bus'],
    ['den-haag', 'parasol'],
    ['the-hague', 'parasol'],
  ])('gives %s its own landmark', (slug, name) => {
    expect(landmarkFor(slug)).toBe(name);
    expect(LANDMARKS).toHaveProperty(name);
  });

  it('gives every other city the poster pillar', () => {
    for (const slug of ['groningen', '', 'constructor']) expect(landmarkFor(slug)).toBe('pillar');
  });
});
