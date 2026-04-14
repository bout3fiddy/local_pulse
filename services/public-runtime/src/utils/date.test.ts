import { describe, it, expect } from 'vitest';
import {
  fromDatetimeLocalValue,
  formatSingleDate,
  formatTime24h,
  formatTimeRange24h,
  formatRelativeDate,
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
      expect(result.date).toBeNull();
      expect(result.extraCount).toBe(0);
    });

    it('returns the primary date when a single datetime is provided', () => {
      const result = getDateBadgeData('2025-03-15T20:00:00Z', null);

      expect(result.isTba).toBe(false);
      expect(result.date?.day).toBe(15);
      expect(result.date?.month).toMatch(/MAR/i);
      expect(result.extraCount).toBe(0);
    });

    it('surfaces extraCount for multi-date events (same month)', () => {
      const result = getDateBadgeData('2025-03-15T20:00:00Z', [
        '2025-03-15T00:00:00Z',
        '2025-03-17T00:00:00Z',
        '2025-03-16T00:00:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.date?.day).toBe(15);
      expect(result.date?.month).toMatch(/MAR/i);
      expect(result.extraCount).toBe(2);
    });

    it('never morphs across months — primary date only, pip counts the rest', () => {
      const result = getDateBadgeData('2025-03-31T20:00:00Z', [
        '2025-03-31T00:00:00Z',
        '2025-04-01T00:00:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.date?.month).toMatch(/MAR/i);
      expect(result.date?.day).toBe(31);
      expect(result.extraCount).toBe(1);
    });

    it('falls back to datetimes[0] when datetime is null', () => {
      const result = getDateBadgeData(null, [
        '2025-05-20T19:00:00Z',
        '2025-05-21T19:00:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.date?.day).toBe(20);
      expect(result.extraCount).toBe(1);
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

  describe('formatTime24h', () => {
    it('renders UTC hours/minutes as HH:MM', () => {
      expect(formatTime24h('2026-05-23T23:00:00Z')).toBe('23:00');
      expect(formatTime24h('2026-05-23T06:05:00Z')).toBe('06:05');
    });

    it('returns empty string for invalid input', () => {
      expect(formatTime24h('not-a-date')).toBe('');
    });
  });

  describe('formatTimeRange24h', () => {
    it('flags crossesMidnight when stop falls on a later UTC day', () => {
      const result = formatTimeRange24h('2026-05-23T23:00:00Z', '2026-05-24T06:00:00Z');
      expect(result.startTime).toBe('23:00');
      expect(result.endTime).toBe('06:00');
      expect(result.crossesMidnight).toBe(true);
    });

    it('does not flag crossesMidnight for same-day ranges', () => {
      const result = formatTimeRange24h('2026-05-23T10:00:00Z', '2026-05-23T12:00:00Z');
      expect(result.crossesMidnight).toBe(false);
    });
  });

  describe('formatRelativeDate', () => {
    const ref = new Date('2026-04-13T12:00:00Z');
    it('returns "Today" for same-day', () => {
      expect(formatRelativeDate('2026-04-13T19:00:00Z', ref)).toBe('Today');
    });
    it('returns "Tomorrow" for next day', () => {
      expect(formatRelativeDate('2026-04-14T19:00:00Z', ref)).toBe('Tomorrow');
    });
    it('returns "In N days" for <14 days ahead', () => {
      expect(formatRelativeDate('2026-04-22T19:00:00Z', ref)).toBe('In 9 days');
    });
    it('returns "In N weeks" when >= 14 days ahead', () => {
      expect(formatRelativeDate('2026-04-30T19:00:00Z', ref)).toBe('In 2 weeks');
    });
    it('returns "Past" for earlier dates', () => {
      expect(formatRelativeDate('2026-04-12T00:00:00Z', ref)).toBe('Past');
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
