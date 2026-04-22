import { describe, it, expect } from 'vitest';
import {
  fromDatetimeLocalValue,
  formatSingleDate,
  formatTime24h,
  formatTimeRange24h,
  formatRelativeDate,
  formatRelativeOffset,
  formatShortDayLabel,
  formatDayRangeLabel,
  formatMonthDayRange,
  formatWeekdayMonthDay,
  getDateBadgeData,
  formatShortDate,
  formatFullDate,
  formatCompactDate,
  formatTime,
  formatTime2Digit,
  getZonedOffsetMinutes,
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

    it('returns extraCount=0 when multiple datetimes share a single calendar day', () => {
      const result = getDateBadgeData(null, [
        '2026-05-05T14:00:00Z',
        '2026-05-05T18:30:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.date?.day).toBe(5);
      expect(result.extraCount).toBe(0);
    });

    it('counts unique zoned days when datetimes mix same-day and cross-day entries', () => {
      const result = getDateBadgeData(null, [
        '2026-05-05T14:00:00Z',
        '2026-05-05T18:30:00Z',
        '2026-05-07T19:00:00Z',
      ]);

      expect(result.isTba).toBe(false);
      expect(result.date?.day).toBe(5);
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

    it('renders formatTime in Europe/Amsterdam wall-clock', () => {
      // 2026-04-15T20:00:00+02:00 is CEST wall-clock 20:00 in Amsterdam.
      expect(formatTime('2026-04-15T20:00:00+02:00')).toMatch(/^8:00\b/);
    });

    it('renders formatTime2Digit in Europe/Amsterdam wall-clock', () => {
      expect(formatTime2Digit('2026-04-15T20:00:00+02:00')).toMatch(/^08:00\b/);
    });
  });

  describe('formatTime24h', () => {
    it('renders HH:MM in Europe/Amsterdam wall-clock', () => {
      // CEST (+02:00) input — wall-clock hours/minutes preserved.
      expect(formatTime24h('2026-05-23T23:00:00+02:00')).toBe('23:00');
      expect(formatTime24h('2026-05-23T06:05:00+02:00')).toBe('06:05');
    });

    it('converts UTC input to Europe/Amsterdam wall-clock', () => {
      // 23:00 UTC on 2026-05-23 = 01:00 CEST on 2026-05-24.
      expect(formatTime24h('2026-05-23T23:00:00Z')).toBe('01:00');
    });

    it('matches what an agent writes for the Tonic Walter doors time', () => {
      // Regression for the date-badge/lineup_text mismatch: +02:00 ISO
      // string from the agent should render as the wall-clock the source
      // page shows.
      expect(formatTime24h('2026-04-15T20:00:00+02:00')).toBe('20:00');
      expect(formatTime24h('2026-04-15T22:30:00+02:00')).toBe('22:30');
    });

    it('returns empty string for invalid input', () => {
      expect(formatTime24h('not-a-date')).toBe('');
    });
  });

  describe('formatTimeRange24h', () => {
    it('flags crossesMidnight when stop falls on a later Amsterdam day', () => {
      const result = formatTimeRange24h(
        '2026-05-23T23:00:00+02:00',
        '2026-05-24T06:00:00+02:00',
      );
      expect(result.startTime).toBe('23:00');
      expect(result.endTime).toBe('06:00');
      expect(result.crossesMidnight).toBe(true);
    });

    it('does not flag crossesMidnight for same-day Amsterdam ranges', () => {
      const result = formatTimeRange24h(
        '2026-05-23T10:00:00+02:00',
        '2026-05-23T12:00:00+02:00',
      );
      expect(result.crossesMidnight).toBe(false);
    });

    it('does not flag crossesMidnight when UTC crosses but Amsterdam does not', () => {
      // 23:00 UTC = 01:00 Amsterdam next day; 06:00 UTC next day = 08:00
      // Amsterdam same day. Same Amsterdam day — no crossing.
      const result = formatTimeRange24h('2026-05-23T23:00:00Z', '2026-05-24T06:00:00Z');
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

  describe('formatWeekdayMonthDay', () => {
    it('returns "Wday Month D" with full month name', () => {
      expect(formatWeekdayMonthDay('2026-12-05T20:00:00Z')).toBe('Sat December 5');
    });

    it('labels the venue-local day when UTC rolls into the next Amsterdam day', () => {
      // 2026-04-15T22:30:00Z = Apr 16 00:30 CEST — the Amsterdam-local day.
      // Regression guard for UTC-vs-zoned label drift on late-night events.
      expect(formatWeekdayMonthDay('2026-04-15T22:30:00Z')).toBe('Thu April 16');
    });

    it('returns empty string for invalid input', () => {
      expect(formatWeekdayMonthDay('not-a-date')).toBe('');
    });
  });

  describe('formatShortDayLabel', () => {
    it('returns "Wday D" by default', () => {
      expect(formatShortDayLabel('2026-12-09T13:00:00Z')).toBe('Wed 9');
    });

    it('includes full month when requested', () => {
      expect(formatShortDayLabel('2026-12-02T19:00:00Z', { includeMonth: true })).toBe('Wed 2 December');
    });
  });

  describe('formatDayRangeLabel', () => {
    it('always includes day numbers alongside the weekday range', () => {
      expect(
        formatDayRangeLabel('2026-12-09T13:00:00Z', '2026-12-12T13:00:00Z'),
      ).toBe('Wed 9 – Sat 12');
      expect(
        formatDayRangeLabel('2026-12-09T13:00:00Z', '2026-12-17T13:00:00Z'),
      ).toBe('Wed 9 – Thu 17');
    });
  });

  describe('formatMonthDayRange', () => {
    it('collapses months when the range stays within one, using full month name', () => {
      expect(
        formatMonthDayRange('2026-12-09T13:00:00Z', '2026-12-13T22:00:00Z'),
      ).toBe('December 9 – 13');
    });

    it('prints both months when the range crosses a month boundary', () => {
      expect(
        formatMonthDayRange('2026-11-29T22:00:00Z', '2026-12-03T05:00:00Z'),
      ).toBe('November 29 – December 3');
    });
  });

  describe('formatRelativeOffset', () => {
    const ref = '2026-12-02T19:00:00Z';

    it('returns empty for same-day or negative offsets', () => {
      expect(formatRelativeOffset(ref, ref)).toBe('');
      expect(formatRelativeOffset('2026-11-30T19:00:00Z', ref)).toBe('');
    });

    it('returns "+N days" for <14 day diff', () => {
      expect(formatRelativeOffset('2026-12-05T19:00:00Z', ref)).toBe('+3 days');
    });

    it('returns "+N weeks" for 14 ≤ diff < 60', () => {
      expect(formatRelativeOffset('2026-12-16T19:00:00Z', ref)).toBe('+2 weeks');
      expect(formatRelativeOffset('2026-12-30T19:00:00Z', ref)).toBe('+4 weeks');
    });

    it('returns "+N months" for ≥ 60 day diff', () => {
      expect(formatRelativeOffset('2027-02-15T19:00:00Z', ref)).toBe('+3 months');
    });

    it('counts days against the venue-local day, not UTC', () => {
      // Reference 2026-04-15T22:30:00Z = Apr 16 00:30 CEST → Apr 16 venue day.
      // Target 2026-04-17T10:00:00Z = Apr 17 12:00 CEST → Apr 17 venue day.
      // Venue diff = 1 day; UTC diff = 2 days. Zoned semantics must prevail.
      expect(
        formatRelativeOffset('2026-04-17T10:00:00Z', '2026-04-15T22:30:00Z'),
      ).toBe('+1 days');
    });
  });

  describe('datetime-local helpers', () => {
    it('formats ISO instants as Europe/Amsterdam wall-clock', () => {
      // 12:34 UTC on 2025-06-15 is 14:34 CEST (Amsterdam, UTC+2 in summer).
      expect(toDatetimeLocalValue('2025-06-15T12:34:00Z')).toBe('2025-06-15T14:34');
      // 12:34 CEST with explicit +02:00 is the same wall-clock Amsterdam time.
      expect(toDatetimeLocalValue('2025-06-15T12:34:00+02:00')).toBe('2025-06-15T12:34');
    });

    it('formats winter (CET) ISO instants as Europe/Amsterdam wall-clock', () => {
      // 12:34 UTC on 2026-01-15 is 13:34 CET (Amsterdam, UTC+1 in winter).
      expect(toDatetimeLocalValue('2026-01-15T12:34:00Z')).toBe('2026-01-15T13:34');
    });

    it('parses datetime-local values as Amsterdam wall-clock with +02:00 (CEST) offset', () => {
      // Emits offset-bearing ISO so the value is accepted by the
      // canonical writer schema (`DateTimeAmsterdam`) — `Z` would be
      // rejected. 12:34 Amsterdam in June is CEST (+02:00).
      expect(fromDatetimeLocalValue('2025-06-15T12:34')).toBe('2025-06-15T12:34:00+02:00');
      // Seconds / fractional seconds are accepted and ignored.
      expect(fromDatetimeLocalValue('2025-06-15T12:34:00')).toBe('2025-06-15T12:34:00+02:00');
      expect(fromDatetimeLocalValue('2025-06-15T12:34:00.000')).toBe('2025-06-15T12:34:00+02:00');
      expect(fromDatetimeLocalValue('')).toBeNull();
    });

    it('parses winter datetime-local values as Amsterdam wall-clock with +01:00 (CET) offset', () => {
      // 12:34 Amsterdam in January is CET (+01:00).
      expect(fromDatetimeLocalValue('2026-01-15T12:34')).toBe('2026-01-15T12:34:00+01:00');
    });

    it('round-trips Amsterdam wall-clock through datetime-local helpers', () => {
      const roundTripped = toDatetimeLocalValue(fromDatetimeLocalValue('2026-04-15T20:30') as string);
      expect(roundTripped).toBe('2026-04-15T20:30');
    });

    it('round-trips wall-clock instants on the DST autumn-fallback day', () => {
      // Oct 25 2026 02:00 CEST → 03:00 is the fallback ambiguity day.
      // A wall-clock of 23:00 on that date is unambiguously pre-fallback
      // (CEST) and must round-trip losslessly.
      const roundTripped = toDatetimeLocalValue(
        fromDatetimeLocalValue('2026-10-25T23:00') as string,
      );
      expect(roundTripped).toBe('2026-10-25T23:00');
    });

    it('round-trips wall-clock instants after a DST spring-forward', () => {
      // Mar 29 2026 02:00 CET → 03:00 CEST is the spring-forward transition.
      // A wall-clock of 04:30 is unambiguously post-transition (CEST) and
      // must round-trip losslessly under the two-pass offset solver.
      // Regression guard: a single-pass offset sample produced a drift of
      // one hour around DST edges.
      const roundTripped = toDatetimeLocalValue(
        fromDatetimeLocalValue('2026-03-29T04:30') as string,
      );
      expect(roundTripped).toBe('2026-03-29T04:30');
    });

    it('round-trips wall-clock instants the night before spring-forward', () => {
      // 23:30 on Mar 28 2026 is plain CET — checks we did not regress
      // the pre-DST evening path while fixing the gap day.
      const roundTripped = toDatetimeLocalValue(
        fromDatetimeLocalValue('2026-03-28T23:30') as string,
      );
      expect(roundTripped).toBe('2026-03-28T23:30');
    });
  });

  describe('getZonedOffsetMinutes', () => {
    // Regression (Codex P2): pre-fix the offset was computed from the raw
    // ms diff which picked up fractional minutes from non-zero seconds
    // and snapped to +119 / -61 after Math.round — producing invalid
    // Yahoo calendar URLs like `+0159` instead of `+0200`.
    it('returns the whole-minute offset regardless of seconds in the input', () => {
      const summerAligned = new Date('2026-06-15T12:00:00Z');
      const summerWithSeconds = new Date('2026-06-15T12:00:31Z');
      const summerWithMillis = new Date('2026-06-15T12:00:00.789Z');
      expect(getZonedOffsetMinutes(summerAligned)).toBe(120);
      expect(getZonedOffsetMinutes(summerWithSeconds)).toBe(120);
      expect(getZonedOffsetMinutes(summerWithMillis)).toBe(120);
    });

    it('returns +60 for winter Amsterdam instants with seconds', () => {
      const winterWithSeconds = new Date('2026-02-15T12:00:45Z');
      expect(getZonedOffsetMinutes(winterWithSeconds)).toBe(60);
    });
  });
});
