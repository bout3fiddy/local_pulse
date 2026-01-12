import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { calculateActiveIndex, getEffectiveCardWidth } from './PosterCarousel';

describe('getEffectiveCardWidth', () => {
  const originalInnerWidth = globalThis.window?.innerWidth;

  afterEach(() => {
    if (typeof globalThis.window !== 'undefined') {
      Object.defineProperty(globalThis.window, 'innerWidth', {
        value: originalInnerWidth,
        writable: true,
      });
    }
  });

  it('returns 85% of viewport width', () => {
    Object.defineProperty(globalThis.window, 'innerWidth', {
      value: 375,
      writable: true,
    });
    expect(getEffectiveCardWidth()).toBe(375 * 0.85);
  });

  it('caps at 400px max width', () => {
    Object.defineProperty(globalThis.window, 'innerWidth', {
      value: 600,
      writable: true,
    });
    // 600 * 0.85 = 510, but capped at 400
    expect(getEffectiveCardWidth()).toBe(400);
  });
});

describe('calculateActiveIndex', () => {
  const GAP = 16;

  beforeEach(() => {
    // Set viewport to 375px (typical mobile)
    // Card width = 375 * 0.85 = 318.75
    Object.defineProperty(globalThis.window, 'innerWidth', {
      value: 375,
      writable: true,
    });
  });

  const CARD_WIDTH = 375 * 0.85; // 318.75
  const TOTAL_CARD_WIDTH = CARD_WIDTH + GAP; // 334.75

  it('returns 0 when scrollLeft is 0', () => {
    expect(calculateActiveIndex(0, 5, GAP)).toBe(0);
  });

  it('returns 0 when there are no cards', () => {
    expect(calculateActiveIndex(100, 0, GAP)).toBe(0);
  });

  it('returns correct index when scrolled to second card', () => {
    const scrollLeft = TOTAL_CARD_WIDTH;
    expect(calculateActiveIndex(scrollLeft, 5, GAP)).toBe(1);
  });

  it('returns correct index when scrolled to third card', () => {
    const scrollLeft = TOTAL_CARD_WIDTH * 2;
    expect(calculateActiveIndex(scrollLeft, 5, GAP)).toBe(2);
  });

  it('rounds to nearest index when scroll is between cards', () => {
    const halfwayBetween = TOTAL_CARD_WIDTH * 1.5;
    expect(calculateActiveIndex(halfwayBetween, 5, GAP)).toBe(2);
  });

  it('clamps to max index when scrolled past end', () => {
    const pastEnd = TOTAL_CARD_WIDTH * 10;
    expect(calculateActiveIndex(pastEnd, 5, GAP)).toBe(4);
  });

  it('clamps to 0 when scroll is negative', () => {
    expect(calculateActiveIndex(-100, 5, GAP)).toBe(0);
  });

  it('handles single card correctly', () => {
    expect(calculateActiveIndex(0, 1, GAP)).toBe(0);
    expect(calculateActiveIndex(100, 1, GAP)).toBe(0);
  });
});
