import { describe, expect, it } from 'vitest';
import { beats, phase } from './timeline';

describe('phase', () => {
  it('runs 0..1 through its window and holds at both ends', () => {
    expect([1, 2, 3, 4, 9].map((t) => phase(t, 2, 2))).toEqual([0, 0, 0.5, 1, 1]);
    expect(phase(0.5, 2)).toBe(0.25);
  });
});

describe('beats', () => {
  const script = beats([
    { name: 'walk', from: [0, 0], to: [30, 40], speed: 10 },
    { name: 'stare', seconds: 2 },
    { name: 'walk', to: [0, 40], seconds: 3, face: -1 },
    { name: 'bow', seconds: 1 },
  ]);

  it('times a walk by its speed and adds everything up', () => {
    expect(script.when('stare')).toBe(5);
    expect(script.total).toBe(11);
    expect(script.names).toEqual(['walk', 'stare', 'walk', 'bow']);
  });

  it('says where everybody is', () => {
    expect(script.at(2.5)).toMatchObject({ beat: 'walk', u: 0.5, s: 2.5, x: 15, y: 20, dist: 25, face: 1 });
  });

  it('starts each beat where the last one stopped, still facing the same way', () => {
    expect(script.at(6)).toMatchObject({ beat: 'stare', u: 0.5, x: 30, y: 40, dist: 50, face: 1 });
    expect(script.at(10)).toMatchObject({ beat: 'bow', u: 0, x: 0, y: 40, dist: 80, face: -1 });
  });

  it('has nobody on stage outside the script', () => {
    expect(script.at(-0.1)).toBeNull();
    expect(script.at(script.total)).toBeNull();
  });

  it('finds a moment by name, taking the first when a name returns', () => {
    expect(script.when('walk', 0.5)).toBe(2.5);
    expect(script.when('bow', 0.5)).toBe(10.5);
  });

  it('explains what a beat is missing', () => {
    expect(() => beats([{ name: 'dither' }])).toThrow(/"dither" needs seconds/);
  });
});
