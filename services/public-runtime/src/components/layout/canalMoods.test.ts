import { describe, expect, it } from 'vitest';
import { createCanalMoods } from './canalMoods';

const FRAME = 1 / 15;

/** Plays `seconds` of drawings and returns them. */
function play(moods: ReturnType<typeof createCanalMoods>, from: number, seconds: number, onCat = false, onDuckling = false) {
  return Array.from({ length: Math.round(seconds / FRAME) }, (_, i) => moods(from + i * FRAME, onCat, onDuckling));
}

describe('canal moods', () => {
  it('leaves everybody alone until somebody comes by', () => {
    for (const { bliss, dive } of play(createCanalMoods(), 0, 5)) {
      expect(bliss).toBe(0);
      expect(dive).toBe(0);
    }
  });

  it('arches the cat gradually, and lets it settle again afterwards', () => {
    const moods = createCanalMoods();
    const petted = play(moods, 100, 1.5, true).map(({ bliss }) => bliss);
    expect(petted[0]).toBeLessThan(0.5);
    expect(petted.at(-1)).toBeGreaterThan(0.95);
    expect(play(moods, 101.5, 4).at(-1)?.bliss).toBe(0);
  });

  it('dives once per touch and comes back up, even with the pointer still there', () => {
    const dives = play(createCanalMoods(), 100, 8, false, true).map(({ dive }) => dive);
    expect(Math.max(...dives)).toBe(1);
    expect(dives.filter((dive, i) => dive > 0 && !(dives[i - 1] > 0))).toHaveLength(1);
    expect(dives.at(-1)).toBe(0);
  });

  it('dives again when touched again', () => {
    const moods = createCanalMoods();
    moods(10, false, true);
    play(moods, 10 + FRAME, 3);
    moods(14, false, true);
    expect(moods(14.8, false, false).dive).toBe(1);
  });
});
