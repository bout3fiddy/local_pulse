import { describe, expect, it } from 'vitest';
import { typeset } from './lettering';
import { createStage } from './stage';

const layout = (width: number, height: number) => {
  const stage = createStage(width, height, height * 1.42);
  const moonTop = stage.plan.moon[1] + stage.yt * 0.35 - 26;
  const moonLeft = stage.plan.moon[0] - 26;
  return { stage, type: typeset(stage), moonTop, moonLeft };
};

describe('hero lettering', () => {
  it.each([
    [768, 1024],
    [820, 1180],
    [834, 1194],
  ])('stops the pulse short of the moon on a %ix%i tablet', (width, height) => {
    const { type, moonTop, moonLeft } = layout(width, height);
    expect(type.pulseY + type.pulseWeight).toBeGreaterThan(moonTop - 12);
    expect(type.x + type.pulseLength).toBeLessThan(moonLeft);
  });

  it.each([
    [390, 844],
    [1440, 900],
    [1024, 768],
  ])('underlines the whole name at %ix%i', (width, height) => {
    const { type, stage, moonTop, moonLeft } = layout(width, height);
    const right = type.x + type.pulseLength;
    expect(type.pulseLength * stage.scale).toBeGreaterThan(300);
    expect(type.pulseY + type.pulseWeight < moonTop || right < moonLeft).toBe(true);
  });

  it('keeps every line inside the viewport', () => {
    for (const [width, height] of [[320, 568], [390, 844], [844, 390], [2560, 1440]]) {
      const { type, stage } = layout(width, height);
      expect((type.x + type.pulseLength - stage.xl) * stage.scale).toBeLessThanOrEqual(width);
      expect(type.bottom).toBeLessThan(height * 0.6);
    }
  });
});
