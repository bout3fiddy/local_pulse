import { describe, expect, it } from 'vitest';
import { calculateScrollProgress } from './PosterCarousel';

describe('calculateScrollProgress', () => {
  it('returns zero progress for empty or single-card carousels', () => {
    expect(calculateScrollProgress(0, 1200, 320, 0)).toEqual({ progress: 0, activeIndex: 0 });
    expect(calculateScrollProgress(300, 1200, 320, 1)).toEqual({ progress: 0, activeIndex: 0 });
  });

  it('returns zero progress when there is no scrollable width', () => {
    expect(calculateScrollProgress(200, 640, 640, 5)).toEqual({ progress: 0, activeIndex: 0 });
  });

  it('maps scroll positions to fractional progress across the full index range', () => {
    const stateStart = calculateScrollProgress(0, 2000, 400, 5);
    expect(stateStart).toEqual({ progress: 0, activeIndex: 0 });

    const stateMiddle = calculateScrollProgress(800, 2000, 400, 5);
    expect(stateMiddle).toEqual({ progress: 2, activeIndex: 2 });

    const stateEnd = calculateScrollProgress(1600, 2000, 400, 5);
    expect(stateEnd).toEqual({ progress: 4, activeIndex: 4 });
  });

  it('clamps overscroll values and rounds active index near boundaries', () => {
    const negative = calculateScrollProgress(-250, 2000, 400, 5);
    expect(negative).toEqual({ progress: 0, activeIndex: 0 });

    const overscroll = calculateScrollProgress(99999, 2000, 400, 5);
    expect(overscroll).toEqual({ progress: 4, activeIndex: 4 });

    const fractional = calculateScrollProgress(600, 2000, 400, 5);
    expect(fractional.progress).toBe(1.5);
    expect(fractional.activeIndex).toBe(2);
  });
});
