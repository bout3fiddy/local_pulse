import { describe, expect, it } from 'vitest';
import { calculateVisibleDots } from './CarouselDots';

describe('calculateVisibleDots', () => {
  describe('when total <= 7', () => {
    it('returns all dots at full scale for small lists', () => {
      const dots = calculateVisibleDots(3, 0);
      expect(dots).toHaveLength(3);
      expect(dots).toEqual([
        { index: 0, scale: 'full' },
        { index: 1, scale: 'full' },
        { index: 2, scale: 'full' },
      ]);
    });

    it('returns all dots at full scale for exactly 7 items', () => {
      const dots = calculateVisibleDots(7, 3);
      expect(dots).toHaveLength(7);
      expect(dots.every((dot) => dot.scale === 'full')).toBe(true);
    });
  });

  describe('when total > 7', () => {
    it('keeps a bounded row with trailing hints near the start', () => {
      const dots = calculateVisibleDots(15, 0);
      expect(dots).toEqual([
        { index: 0, scale: 'full' },
        { index: 1, scale: 'full' },
        { index: 2, scale: 'full' },
        { index: 3, scale: 'medium' },
        { index: 14, scale: 'small' },
      ]);
    });

    it('keeps a bounded row with leading hints near the end', () => {
      const dots = calculateVisibleDots(15, 14);
      expect(dots).toEqual([
        { index: 0, scale: 'small' },
        { index: 11, scale: 'medium' },
        { index: 12, scale: 'full' },
        { index: 13, scale: 'full' },
        { index: 14, scale: 'full' },
      ]);
    });

    it('centers active position with edge hints in the middle', () => {
      const dots = calculateVisibleDots(15, 7);
      expect(dots).toEqual([
        { index: 0, scale: 'small' },
        { index: 5, scale: 'medium' },
        { index: 6, scale: 'full' },
        { index: 7, scale: 'full' },
        { index: 8, scale: 'full' },
        { index: 9, scale: 'medium' },
        { index: 14, scale: 'small' },
      ]);
    });

    it('caps visible dots to the fixed maximum for long lists', () => {
      const totals = [8, 10, 20, 50];
      for (const total of totals) {
        for (let active = 0; active < total; active += 1) {
          const dots = calculateVisibleDots(total, active);
          expect(dots.length).toBeLessThanOrEqual(7);
          expect(dots.some((dot) => dot.index === active && dot.scale === 'full')).toBe(true);
        }
      }
    });
  });

  describe('edge cases', () => {
    it('handles totals just above threshold without rendering every index', () => {
      expect(calculateVisibleDots(8, 0).map((dot) => dot.index)).toEqual([0, 1, 2, 3, 7]);
      expect(calculateVisibleDots(8, 4).map((dot) => dot.index)).toEqual([0, 2, 3, 4, 5, 6, 7]);
    });

    it('clamps out-of-range active indices', () => {
      expect(calculateVisibleDots(12, -4)).toEqual(calculateVisibleDots(12, 0));
      expect(calculateVisibleDots(12, 100)).toEqual(calculateVisibleDots(12, 11));
    });
  });
});
