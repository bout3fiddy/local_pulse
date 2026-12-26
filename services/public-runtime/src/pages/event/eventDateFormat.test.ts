import { describe, expect, it } from 'vitest';
import { formatEventSchedule } from './eventDateFormat';

describe('formatEventSchedule', () => {
  // Reference "now" in Amsterdam: Saturday 26 December 2026, 12:00 CET (+01:00)
  const NOW = new Date('2026-12-26T11:00:00Z');

  it('formats a single date in a different year with start and stop times', () => {
    const res = formatEventSchedule(
      [{ start: '2027-01-02T11:00:00+01:00', stop: '2027-01-02T18:45:00+01:00' }],
      NOW,
    );
    expect(res).toMatchObject({
      hasDate: true,
      todayLineIndex: null,
      dateLines: ['Saturday 2 January 2027'],
      timeText: '11:00 to 18:45',
      primaryDayKey: '2027-01-02',
      breadcrumbDateLabel: 'Sat 2 Jan 2027',
    });
  });

  it('omits the year when the event is in the current Amsterdam year', () => {
    const res = formatEventSchedule(
      [{ start: '2026-12-28T20:00:00+01:00' }],
      NOW,
    );
    expect(res).toMatchObject({
      hasDate: true,
      todayLineIndex: null,
      dateLines: ['Monday 28 December'],
      timeText: '20:00',
      primaryDayKey: '2026-12-28',
      breadcrumbDateLabel: 'Mon 28 Dec',
    });
  });

  it('formats past-midnight runs under 24h cleanly without +1D or arrows', () => {
    const res = formatEventSchedule(
      [{ start: '2027-01-02T23:00:00+01:00', stop: '2027-01-03T05:00:00+01:00' }],
      NOW,
    );
    expect(res.dateLines).toEqual(['Saturday 2 January 2027']);
    expect(res.timeText).toBe('23:00 to 05:00');
    expect(res.timeText).not.toContain('→');
    expect(res.timeText).not.toContain('+1D');
  });

  it('formats runs over 24h as a date range with NO Time row', () => {
    const res = formatEventSchedule(
      [{ start: '2026-12-26T10:00:00+01:00', stop: '2027-02-17T22:00:00+01:00' }],
      NOW,
    );
    expect(res.dateLines).toEqual(['26 December 2026 to 17 February 2027']);
    expect(res.timeText).toBeNull();
    expect(res.todayLineIndex).toBe(0);
  });

  it('formats consecutive nights with count and shared time', () => {
    const res = formatEventSchedule(
      [
        { start: '2027-11-05T20:00:00+01:00' },
        { start: '2027-11-06T20:00:00+01:00' },
        { start: '2027-11-07T20:00:00+01:00' },
      ],
      NOW,
    );
    expect(res.dateLines).toEqual(['5 to 7 November 2027, 3 nights']);
    expect(res.timeText).toBe('20:00');
  });

  it('formats scattered dates one per line (including >6 dates for toggle)', () => {
    const ranges = [
      { start: '2027-01-05T20:00:00+01:00' },
      { start: '2027-01-12T20:00:00+01:00' },
      { start: '2027-01-19T20:00:00+01:00' },
      { start: '2027-01-26T20:00:00+01:00' },
      { start: '2027-02-02T20:00:00+01:00' },
      { start: '2027-02-09T20:00:00+01:00' },
      { start: '2027-02-16T20:00:00+01:00' },
      { start: '2027-02-23T20:00:00+01:00' },
    ];
    const res = formatEventSchedule(ranges, NOW);
    expect(res.dateLines).toHaveLength(8);
    expect(res.dateLines[0]).toBe('Tuesday 5 January 2027');
    expect(res.dateLines[7]).toBe('Tuesday 23 February 2027');
    expect(res.timeText).toBe('20:00');
  });

  it('embeds per-date times when scattered dates have different times', () => {
    const res = formatEventSchedule(
      [
        { start: '2027-01-05T19:00:00+01:00' },
        { start: '2027-01-12T21:30:00+01:00' },
      ],
      NOW,
    );
    expect(res.dateLines).toEqual([
      'Tuesday 5 January 2027, 19:00',
      'Tuesday 12 January 2027, 21:30',
    ]);
    expect(res.timeText).toBeNull();
  });

  it('determines Today in Europe/Amsterdam local time across UTC midnight', () => {
    // 2026-12-26T23:30:00Z is 2026-12-27T00:30:00+01:00 in Amsterdam
    const amsterdamDec27 = new Date('2026-12-26T23:30:00Z');

    const dec26Event = formatEventSchedule(
      [{ start: '2026-12-26T20:00:00+01:00' }],
      amsterdamDec27,
    );
    const dec27Event = formatEventSchedule(
      [{ start: '2026-12-27T20:00:00+01:00' }],
      amsterdamDec27,
    );

    expect(dec26Event.todayLineIndex).toBeNull();
    expect(dec27Event.todayLineIndex).toBe(0);
  });

  it('points Today at the matching date, not the first one', () => {
    const now = new Date('2027-01-12T12:00:00Z');
    const sameTime = formatEventSchedule(
      [{ start: '2027-01-05T20:00:00+01:00' }, { start: '2027-01-12T20:00:00+01:00' }],
      now,
    );
    expect(sameTime.dateLines[sameTime.todayLineIndex!]).toBe('Tuesday 12 January');

    const mixedTimes = formatEventSchedule(
      [{ start: '2027-01-05T19:00:00+01:00' }, { start: '2027-01-12T21:30:00+01:00' }],
      now,
    );
    expect(mixedTimes.dateLines[mixedTimes.todayLineIndex!]).toBe('Tuesday 12 January, 21:30');
  });

  it('marks an in-progress multi-day run as Today', () => {
    const midRun = new Date('2027-01-15T12:00:00Z');
    const res = formatEventSchedule(
      [{ start: '2026-12-26T10:00:00+01:00', stop: '2027-02-17T22:00:00+01:00' }],
      midRun,
    );
    expect(res.todayLineIndex).toBe(0);
    expect(res.dateLines).toEqual(['26 December 2026 to 17 February 2027']);
    expect(res.timeText).toBeNull();
  });

  it('handles missing dates with "Date not announced" and no Time row', () => {
    expect(formatEventSchedule([], NOW)).toEqual({
      hasDate: false,
      todayLineIndex: null,
      dateLines: ['Date not announced'],
      timeText: null,
      primaryDayKey: null,
      breadcrumbDateLabel: null,
    });
  });

  it('omits Time row for date-only and midnight-placeholder timestamps', () => {
    const dateOnly = formatEventSchedule([{ start: '2027-03-10' }], NOW);
    expect(dateOnly.dateLines).toEqual(['Wednesday 10 March 2027']);
    expect(dateOnly.timeText).toBeNull();

    const midnightPlaceholder = formatEventSchedule(
      [{ start: '2027-03-10T00:00:00+01:00' }],
      NOW,
    );
    expect(midnightPlaceholder.timeText).toBeNull();
  });
});
