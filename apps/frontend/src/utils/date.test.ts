import { describe, it, expect } from 'vitest';
import {
  formatSingleDate,
  getDateBadgeData,
  formatShortDate,
} from './date';

describe('date utils', () => {
  describe('formatSingleDate', () => {
    it('formats ISO string to month and day', () => {
      const result = formatSingleDate('2025-03-15T20:00:00Z');

      expect(result.day).toBe(15);
      expect(result.month).toMatch(/MAR/i);
    });

    it('handles different months', () => {
      expect(formatSingleDate('2025-01-01').month).toMatch(/JAN/i);
      expect(formatSingleDate('2025-12-31').month).toMatch(/DEC/i);
    });
  });

  describe('getDateBadgeData', () => {
    it('returns TBA when no dates provided', () => {
      const result = getDateBadgeData(null);

      expect(result.isTba).toBe(true);
      expect(result.date).toBeNull();
    });

    it('returns single date when datetime provided', () => {
      const result = getDateBadgeData('2025-03-15T20:00:00Z');

      expect(result.isTba).toBe(false);
      expect(result.date?.day).toBe(15);
    });
  });

  describe('formatShortDate', () => {
    it('formats date string to short format', () => {
      const result = formatShortDate('2025-03-15');

      expect(result).toMatch(/Mar/i);
      expect(result).toContain('15');
    });

    it('returns empty string for null input', () => {
      expect(formatShortDate(null)).toBe('');
    });
  });
});
