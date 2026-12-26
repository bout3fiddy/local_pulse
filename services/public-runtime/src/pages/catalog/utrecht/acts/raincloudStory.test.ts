import { describe, expect, it } from 'vitest';
import { INK_PALETTES } from '@/lib/ink/palette';
import { createPen } from '@/lib/ink/pen';
import { quiet } from '../signals';
import { createStage } from '../stage';
import { OPENING } from '../timeline';
import { cat } from './cat';
import { cyclist } from './cyclist';
import { raincloudStory } from './raincloudStory';
import { raincloudWalker } from './raincloudWalker';
import type { Act } from './types';

/** A 2D context that ignores everything except fills. */
const context = (onFill = () => {}) =>
  new Proxy({}, { get: (_, key) => (key === 'fill' ? onFill : () => {}), set: () => true }) as CanvasRenderingContext2D;

describe.each([
  ['wide', 1440, 900],
  ['upright', 390, 844],
])('raincloud story on the %s stage', (_name, width, height) => {
  const stage = createStage(width, height, height * 1.42);
  const story = raincloudStory(stage);
  const { script, showtime, period } = story;
  const pen = createPen(context(), INK_PALETTES.dark);
  const walker = raincloudWalker(pen, stage);

  const signalsAt = (t: number) => {
    const signals = quiet();
    walker.signal?.(t, signals);
    cyclist(pen, stage).signal?.(t, signals);
    return signals;
  };
  /** How much ink an act spends on one frame. */
  const inkSpent = (act: Act, t: number, signals = signalsAt(t)) => {
    let fills = 0;
    act(createPen(context(() => void fills++), INK_PALETTES.dark), stage).draw(t, signals);
    return fills;
  };

  it('opens on the walk under the cloud', () => {
    expect(script.at(story.clock(OPENING))?.beat).toBe('trudge');
  });

  it('pets the cat during the petting and at no other time', () => {
    expect(signalsAt(showtime(script.when('pet', 0.5))).pettingCat).toBe(1);
    for (const beat of script.names.filter((name) => name !== 'pet'))
      expect(signalsAt(showtime(script.when(beat, 0.5))).pettingCat).toBeLessThan(0.05);
  });

  it('strokes from the ears to the back', () => {
    const strokes = Array.from({ length: 30 }, (_, i) => signalsAt(showtime(script.when('pet', i / 30))).petStroke);
    expect(Math.min(...strokes)).toBeLessThan(0.1);
    expect(Math.max(...strokes)).toBeGreaterThan(0.9);
  });

  it('stands within reach of the cat', () => {
    const [x] = stage.anchors.bridgeRailingCat;
    expect(Math.abs((script.at(script.when('pet', 0.5))?.x ?? 0) - x)).toBeLessThan(90);
  });

  it('keeps the bike away from the bang, the coat and the cat', () => {
    for (const beat of ['throw', 'bonk', 'poof', 'relief', 'shrug', 'toss', 'pet'] as const) {
      const s = script.when(beat, 0.5);
      const { bikeX } = signalsAt(showtime(s));
      expect(Math.abs(bikeX - (script.at(s)?.x ?? 0))).toBeGreaterThan(120);
    }
  });

  it('leaves the page empty before it starts again', () => {
    expect(script.total).toBeLessThan(period);
    const gap = showtime(period - 0.05);
    expect(script.at(story.clock(gap))).toBeNull();
    expect(inkSpent(raincloudWalker, gap)).toBe(0);
    const first = script.at(0);
    const last = script.at(script.total - 0.001);
    for (const moment of [first, last]) {
      const x = moment?.x ?? 0;
      expect(x < stage.xl - 50 || x > stage.xr + 50).toBe(true);
    }
  });

  it('gets hearts out of the cat, which otherwise minds its notes', () => {
    const t = 6.5 * 4 + 1;
    const alone = inkSpent(cat, t, quiet());
    expect(inkSpent(cat, t, { ...quiet(), pettingCat: 1 })).toBeGreaterThan(alone);
    // most of the loop belongs to the notes
    const times = Array.from({ length: 100 }, (_, i) => OPENING + (i / 100) * period);
    expect(times.filter((time) => signalsAt(time).pettingCat === 0).length).toBeGreaterThan(80);
  });
});
