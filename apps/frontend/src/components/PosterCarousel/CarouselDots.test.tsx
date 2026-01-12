import { describe, expect, it } from 'vitest';
import { calculateVisibleDots } from './CarouselDots';

describe('calculateVisibleDots', () => {
  describe('when total <= 7 (MAX_VISIBLE_DOTS)', () => {
    it('returns all dots at full scale for 3 items', () => {
      const dots = calculateVisibleDots(3, 0);
      expect(dots).toHaveLength(3);
      expect(dots.every((d) => d.scale === 'full')).toBe(true);
      expect(dots.map((d) => d.index)).toEqual([0, 1, 2]);
    });

    it('returns all dots at full scale for 7 items', () => {
      const dots = calculateVisibleDots(7, 3);
      expect(dots).toHaveLength(7);
      expect(dots.every((d) => d.scale === 'full')).toBe(true);
    });

    it('handles single item', () => {
      const dots = calculateVisibleDots(1, 0);
      expect(dots).toHaveLength(1);
      expect(dots[0]).toEqual({ index: 0, scale: 'full' });
    });
  });

  describe('when total > 7 (sliding window)', () => {
    it('shows first items with trailing indicator when active is at start', () => {
      const dots = calculateVisibleDots(15, 0);

      // Should show: 0,1,2,3,4 (full) + 5 (medium) + 14 (small)
      expect(dots.some((d) => d.index === 0 && d.scale === 'full')).toBe(true);
      expect(dots.some((d) => d.index === 14 && d.scale === 'small')).toBe(true);
    });

    it('shows last items with leading indicator when active is at end', () => {
      const dots = calculateVisibleDots(15, 14);

      // Should show: 0 (small) + leading medium + 10-14 (full)
      expect(dots.some((d) => d.index === 0 && d.scale === 'small')).toBe(true);
      expect(dots.some((d) => d.index === 14 && d.scale === 'full')).toBe(true);
    });

    it('shows window centered on active when in middle', () => {
      const dots = calculateVisibleDots(15, 7);

      // Should show: 0 (small) + 6 (medium) + 5,6,7,8,9 (full) + 8 (medium) + 14 (small)
      // Active = 7, halfWindow = 2, so window is 5-9
      expect(dots.some((d) => d.index === 7 && d.scale === 'full')).toBe(true);
      expect(dots.some((d) => d.index === 0 && d.scale === 'small')).toBe(true);
      expect(dots.some((d) => d.index === 14 && d.scale === 'small')).toBe(true);
    });

    it('includes medium-scale dots as transition indicators', () => {
      const dots = calculateVisibleDots(20, 10);
      const mediumDots = dots.filter((d) => d.scale === 'medium');

      // Should have medium dots between small endpoints and full window
      expect(mediumDots.length).toBeGreaterThan(0);
    });
  });

  describe('edge cases', () => {
    it('handles 8 items without skipping any indices', () => {
      const dots = calculateVisibleDots(8, 0);

      // All 8 indices must be present (no gaps in navigation)
      const indices = dots.map((d) => d.index).sort((a, b) => a - b);
      expect(indices).toEqual([0, 1, 2, 3, 4, 5, 6, 7]);
    });

    it('includes all indices when active is at the end', () => {
      const total = 15;
      const dots = calculateVisibleDots(total, 14);

      const indices = Array.from(new Set(dots.map((d) => d.index))).sort((a, b) => a - b);
      expect(indices).toEqual(Array.from({ length: total }, (_, i) => i));
    });

    it('returns consistent results for same input', () => {
      const first = calculateVisibleDots(15, 7);
      const second = calculateVisibleDots(15, 7);

      expect(first).toEqual(second);
    });
  });
});
