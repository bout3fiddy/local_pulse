import { describe, it, expect } from 'vitest';
import {
  fromDatetimeLocalValue,
  formatSingleDate,
  getDateBadgeData,
  formatShortDate,
  formatFullDate,
  formatCompactDate,
  formatTime,
  formatTime2Digit,
  toDatetimeLocalValue,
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

    it('uses exact datetime instants for offset timestamps', () => {
      const result = formatSingleDate('2025-03-15T00:30:00+14:00');
      expect(result.month).toMatch(/MAR/i);
      expect(result.day).toBe(14);
    });
  });

  describe('getDateBadgeData', () => {
    it('returns TBA when no dates provided', () => {
      const result = getDateBadgeData(null, null);

      expect(result.isTba).toBe(true);
      expect(result.dates.length).toBe(0);
    });

    it('returns single date when datetime provided', () => {
      const result = getDateBadgeData('2025-03-15T20:00:00Z', null);

      expect(result.isTba).toBe(false);
      expect(result.isMultiDate).toBe(false);
      expect(result.dates[0]?.day).toBe(15);
    });

    it('returns range when multiple datetimes provided', () => {
      const result = getDateBadgeData('2025-03-15T20:00:00Z', [
        '2025-03-15T00:00:00Z',
        '2025-03-17T00:00:00Z',
        '2025-03-16T00:00:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.isMultiDate).toBe(true);
      expect(result.isSameMonthRange).toBe(true);
      expect(result.dates[0]?.day).toBe(15);
      expect(result.dates[1]?.day).toBe(17);
    });

    it('marks ranges across months as not same-month', () => {
      const result = getDateBadgeData('2025-03-31T20:00:00Z', [
        '2025-03-31T00:00:00Z',
        '2025-04-01T00:00:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.isMultiDate).toBe(true);
      expect(result.isSameMonthRange).toBe(false);
      expect(result.dates[0]?.month).toMatch(/MAR/i);
      expect(result.dates[1]?.month).toMatch(/APR/i);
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

  describe('full and compact date formatting', () => {
    it('formats full and compact dates with the year', () => {
      const full = formatFullDate('2025-06-15T12:34:00Z');
      const compact = formatCompactDate('2025-06-15T12:34:00Z');

      expect(full).toContain('2025');
      expect(compact).toContain('2025');
    });
  });

  describe('time formatting', () => {
    it('formats time strings with expected patterns', () => {
      const time = formatTime('2025-06-15T12:34:00Z');
      const time2 = formatTime2Digit('2025-06-15T12:34:00Z');

      expect(time).toMatch(/\d{1,2}:\d{2}/);
      expect(time2).toMatch(/\d{2}:\d{2}/);
    });
  });

  describe('datetime-local helpers', () => {
    it('formats UTC datetimes without applying the local timezone offset', () => {
      expect(toDatetimeLocalValue('2025-06-15T12:34:00Z')).toBe('2025-06-15T12:34');
      expect(toDatetimeLocalValue('2025-06-15T12:34:00+02:00')).toBe('2025-06-15T10:34');
    });

    it('parses datetime-local values back to UTC ISO strings', () => {
      expect(fromDatetimeLocalValue('2025-06-15T12:34')).toBe('2025-06-15T12:34:00.000Z');
      expect(fromDatetimeLocalValue('2025-06-15T12:34:00')).toBe('2025-06-15T12:34:00.000Z');
      expect(fromDatetimeLocalValue('2025-06-15T12:34:00.000')).toBe('2025-06-15T12:34:00.000Z');
      expect(fromDatetimeLocalValue('')).toBeNull();
    });
  });
});
