import { describe, expect, it } from 'vitest';
import { calculateActiveIndex } from './PosterCarousel';

describe('calculateActiveIndex', () => {
  const CONTAINER_WIDTH = 400;
  const GAP = 16;
  const CARD_WIDTH = CONTAINER_WIDTH * 0.85; // 340
  const TOTAL_CARD_WIDTH = CARD_WIDTH + GAP; // 356

  it('returns 0 when scrollLeft is 0', () => {
    expect(calculateActiveIndex(0, CONTAINER_WIDTH, 5, GAP)).toBe(0);
  });

  it('returns 0 when there are no cards', () => {
    expect(calculateActiveIndex(100, CONTAINER_WIDTH, 0, GAP)).toBe(0);
  });

  it('returns correct index when scrolled to second card', () => {
    const scrollLeft = TOTAL_CARD_WIDTH;
    expect(calculateActiveIndex(scrollLeft, CONTAINER_WIDTH, 5, GAP)).toBe(1);
  });

  it('returns correct index when scrolled to third card', () => {
    const scrollLeft = TOTAL_CARD_WIDTH * 2;
    expect(calculateActiveIndex(scrollLeft, CONTAINER_WIDTH, 5, GAP)).toBe(2);
  });

  it('rounds to nearest index when scroll is between cards', () => {
    const halfwayBetween = TOTAL_CARD_WIDTH * 1.5;
    expect(calculateActiveIndex(halfwayBetween, CONTAINER_WIDTH, 5, GAP)).toBe(2);
  });

  it('clamps to max index when scrolled past end', () => {
    const pastEnd = TOTAL_CARD_WIDTH * 10;
    expect(calculateActiveIndex(pastEnd, CONTAINER_WIDTH, 5, GAP)).toBe(4);
  });

  it('clamps to 0 when scroll is negative', () => {
    expect(calculateActiveIndex(-100, CONTAINER_WIDTH, 5, GAP)).toBe(0);
  });

  it('handles single card correctly', () => {
    expect(calculateActiveIndex(0, CONTAINER_WIDTH, 1, GAP)).toBe(0);
    expect(calculateActiveIndex(100, CONTAINER_WIDTH, 1, GAP)).toBe(0);
  });
});
