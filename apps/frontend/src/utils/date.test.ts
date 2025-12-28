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
      const result = getDateBadgeData(null, null);
      
      expect(result.isTba).toBe(true);
      expect(result.isMultiDate).toBe(false);
      expect(result.dates).toHaveLength(0);
    });

    it('returns single date when datetime provided', () => {
      const result = getDateBadgeData('2025-03-15T20:00:00Z', null);
      
      expect(result.isTba).toBe(false);
      expect(result.isMultiDate).toBe(false);
      expect(result.dates).toHaveLength(1);
      expect(result.dates[0].day).toBe(15);
    });

    it('returns date range for multiple datetimes', () => {
      const datetimes = [
        '2025-03-15T20:00:00Z',
        '2025-03-16T20:00:00Z',
        '2025-03-17T20:00:00Z',
      ];
      const result = getDateBadgeData(null, datetimes);
      
      expect(result.isTba).toBe(false);
      expect(result.isMultiDate).toBe(true);
      expect(result.dates).toHaveLength(2);
      expect(result.dates[0].day).toBe(15);
      expect(result.dates[1].day).toBe(17);
    });

    it('prioritizes datetimes array over single datetime', () => {
      const result = getDateBadgeData('2025-01-01', ['2025-03-15', '2025-03-16']);
      
      expect(result.isMultiDate).toBe(true);
      expect(result.dates[0].day).toBe(15);
    });

    it('returns TBA for single-item datetimes without datetime', () => {
      const result = getDateBadgeData(null, ['2025-03-15']);
      
      expect(result.isTba).toBe(true);
      expect(result.isMultiDate).toBe(false);
    });

    it('uses datetime over single-item datetimes array', () => {
      const result = getDateBadgeData('2025-03-15', ['2025-03-15']);
      
      expect(result.isTba).toBe(false);
      expect(result.isMultiDate).toBe(false);
      expect(result.dates).toHaveLength(1);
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
