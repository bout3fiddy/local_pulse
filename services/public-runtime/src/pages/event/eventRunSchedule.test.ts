import { describe, expect, it } from 'vitest';
import { getEventOccurrenceDayKeys, getEventPrimaryIsoForDay } from '@/pages/catalog/catalogTimeUtils';
import { formatEventSchedule } from './eventDateFormat';

const NOW = new Date('2026-12-28T12:00:00+01:00');
const stop = '2027-04-18T10:00:00+02:00';
const week = { start: '2026-10-28T10:00:00+01:00', stop, weekdays: [2, 3, 4, 5, 6] };
const sunday = { start: '2026-11-01T10:30:00+01:00', stop, weekdays: [7] };

describe('formatEventSchedule for runs', () => {
  it('shows one date range and its opening pattern', () => {
    const schedule = formatEventSchedule([{ ...week, except: ['2026-12-31', '2027-01-01'] }, sunday], NOW);
    expect(schedule.dateLines).toEqual([
      '28 October 2026 to 18 April 2027',
      'Tue to Sat, 10:00',
      'Sun, 10:30',
      'Not on 31 December, 1 January',
    ]);
    expect(schedule.todayLineIndex).toBeNull();
    expect(schedule.primaryDayKey).toBe('2026-12-29');
  });

  it('marks today when it is on, and groups two shows on one day', () => {
    const evening = { start: '2026-12-01T20:00:00+01:00', stop: '2026-12-30T20:00:00+01:00', weekdays: [1, 2, 3] };
    const matinee = { start: '2026-12-02T15:00:00+01:00', stop: '2026-12-30T15:00:00+01:00', weekdays: [3] };
    const schedule = formatEventSchedule([evening, matinee], NOW);
    expect(schedule.dateLines).toEqual(['1 to 30 December', 'Mon, Tue, 20:00', 'Wed, 15:00, 20:00']);
    expect(schedule.todayLineIndex).toBe(0);
  });

  it('says every day, leaves out an unknown time, and adds dates outside the pattern', () => {
    const daily = { start: '2026-12-20', stop: '2027-01-05', weekdays: [1, 2, 3, 4, 5, 6, 7] };
    const schedule = formatEventSchedule([daily, { start: '2027-01-09T21:00:00+01:00' }], NOW);
    expect(schedule.dateLines).toEqual([
      '20 December 2026 to 5 January 2027',
      'Every day',
      'Also Saturday 9 January 2027, 21:00',
    ]);
  });
});

describe('city lists', () => {
  it('put a run on its open days only, at that day’s time', () => {
    const start = new Date();
    start.setUTCHours(9, 0, 0, 0);
    const end = new Date(start.getTime() + 20 * 86_400_000);
    const day = (d: Date) => d.toISOString().slice(0, 10);
    const weekday = start.getUTCDay() || 7;
    const event = {
      event_datetime: null,
      event_datetimes: null,
      runs: [{ start: start.toISOString(), stop: end.toISOString(), weekdays: [weekday] }],
    } as unknown as Parameters<typeof getEventOccurrenceDayKeys>[0];
    expect(getEventOccurrenceDayKeys(event)).toEqual(
      [0, 7, 14].map((n) => day(new Date(start.getTime() + n * 86_400_000))),
    );
    expect(getEventPrimaryIsoForDay(event, day(start))).toBe(start.toISOString());
  });
});
