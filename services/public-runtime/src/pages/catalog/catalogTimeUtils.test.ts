import { describe, expect, it } from 'vitest';
import { buildEventSummary } from '@/test-utils/events';
import type { CatalogCity } from '@/lib/api/catalog';
import {
  addDaysToKey,
  bucketTodayEvents,
  buildCalendarMonthGrid,
  buildLaterMonthCounts,
  formatCountryPreview,
  formatCountryWithArticle,
  formatEventRowPrice,
  formatLongDayHeading,
  formatShortDayHeading,
  formatWeekRangeLabel,
  getWeekRangeFromOffset,
  getWeekendDayKeys,
  groupCitiesByCountry,
  indexEventsByDay,
  isEventFree,
} from './catalogTimeUtils';

describe('catalogTimeUtils date formatting & ranges', () => {
  it('formats short and long day headings', () => {
    expect(formatShortDayHeading('2026-12-26')).toBe('Sat 26 Dec');
    expect(formatLongDayHeading('2026-12-26')).toBe('Saturday 26 December');
  });

  it('formats same-month and cross-month week ranges', () => {
    expect(formatWeekRangeLabel('2026-12-28', '2027-01-03', true)).toBe('28 Dec to 3 Jan');
    expect(formatWeekRangeLabel('2026-12-28', '2027-01-03', false)).toBe('28 December to 3 January');
    expect(formatWeekRangeLabel('2027-01-04', '2027-01-10', false)).toBe('4 to 10 January');
  });

  it('computes weekend keys and next week ranges', () => {
    // 2026-12-26 is Saturday
    expect(getWeekendDayKeys('2026-12-26')).toEqual(['2026-12-26', '2026-12-27']);
    // 2026-12-27 is Sunday
    expect(getWeekendDayKeys('2026-12-27')).toEqual(['2026-12-27']);
    // 2026-12-23 is Wednesday
    expect(getWeekendDayKeys('2026-12-23')).toEqual(['2026-12-26', '2026-12-27']);

    const nextWeek = getWeekRangeFromOffset('2026-12-26', 0);
    expect(nextWeek.startKey).toBe('2026-12-28');
    expect(nextWeek.endKey).toBe('2027-01-03');
    expect(nextWeek.dayKeys).toHaveLength(7);

    const followingWeek = getWeekRangeFromOffset('2026-12-26', 1);
    expect(followingWeek.startKey).toBe('2027-01-04');
    expect(followingWeek.endKey).toBe('2027-01-10');
  });

  it('adds days across month and year boundaries', () => {
    expect(addDaysToKey('2026-12-31', 1)).toBe('2027-01-01');
  });
});

describe('catalogTimeUtils event bucketing & pricing', () => {
  it('buckets today events into before18, evening, and late in venue-local time', () => {
    const events = [
      buildEventSummary({ poster_id: '1', title: 'Matinee', event_datetime: '2026-12-26T14:00:00+01:00' }),
      buildEventSummary({ poster_id: '2', title: 'Comedy', event_datetime: '2026-12-26T18:00:00+01:00' }),
      buildEventSummary({ poster_id: '3', title: 'Club Night', event_datetime: '2026-12-26T22:00:00+01:00' }),
    ];

    const buckets = bucketTodayEvents(events, '2026-12-26');
    expect(buckets.before18.map((e) => e.poster_id)).toEqual(['1']);
    expect(buckets.evening.map((e) => e.poster_id)).toEqual(['2']);
    expect(buckets.late.map((e) => e.poster_id)).toEqual(['3']);
  });

  it('indexes multi-day events onto every occurrence day', () => {
    const events = [
      buildEventSummary({
        poster_id: 'multi',
        title: 'Festival',
        event_datetime: '2026-12-26T20:00:00+01:00',
        event_datetimes: ['2026-12-26T20:00:00+01:00', '2026-12-27T20:00:00+01:00'],
      }),
    ];

    const byDay = indexEventsByDay(events);
    expect(byDay.get('2026-12-26')).toHaveLength(1);
    expect(byDay.get('2026-12-27')).toHaveLength(1);
  });

  it('formats free, priced, and missing prices', () => {
    expect(formatEventRowPrice({ free: true, price_unknown: false })).toEqual({
      text: 'Free',
      muted: false,
    });
    expect(
      formatEventRowPrice({ amount: 18.5, currency: 'EUR', free: false, price_unknown: false }),
    ).toEqual({
      text: '€18.5',
      muted: false,
    });
    expect(formatEventRowPrice(null)).toEqual({ text: 'no price given', muted: true });
    expect(
      isEventFree(buildEventSummary({ pricing: { free: true, price_unknown: false } })),
    ).toBe(true);
    expect(
      isEventFree(
        buildEventSummary({
          pricing: { amount: 12, currency: 'EUR', free: false, price_unknown: false },
        }),
      ),
    ).toBe(false);
  });
});

describe('catalogTimeUtils calendar & country grouping', () => {
  it('builds a trimmed current-month calendar and later-month rollups', () => {
    const counts = new Map<string, number>([
      ['2026-12-26', 55],
      ['2027-02-10', 12],
      ['2027-08-05', 7],
    ]);

    const dec = buildCalendarMonthGrid(2026, 12, '2026-12-26', counts, {
      trimWeeksBeforeToday: true,
    });
    // Dec 2026 trimmed to the last 2 weeks starting Mon 21 Dec
    expect(dec.weeks).toHaveLength(2);
    expect(dec.weeks[0]![0]!.dayNumber).toBe(21);
    expect(dec.weeks[0]![0]!.isPast).toBe(true);
    expect(dec.weeks[0]![5]!.isToday).toBe(true);
    expect(dec.weeks[0]![5]!.count).toBe(55);

    const later = buildLaterMonthCounts('2026-12-26', counts);
    expect(later).toHaveLength(6);
    expect(later[0]).toMatchObject({ label: 'February', count: 12 });
    expect(later[5]).toMatchObject({ label: 'July on', count: 7, isOverflow: true });
  });

  it('groups cities by country with activity-ordered previews', () => {
    const sampleCities: CatalogCity[] = [
      {
        city: 'Utrecht',
        slug: 'utrecht',
        country: 'Netherlands',
        venue_count: 55,
        today_count: 9,
        tomorrow_count: 19,
        next_week_count: 75,
        upcoming_count: 729,
        json_url: '/utrecht.json',
        ics_url: '/utrecht.ics',
      },
      {
        city: 'Amsterdam',
        slug: 'amsterdam',
        country: 'Netherlands',
        venue_count: 120,
        today_count: 55,
        tomorrow_count: 33,
        next_week_count: 98,
        upcoming_count: 1286,
        json_url: '/amsterdam.json',
        ics_url: '/amsterdam.ics',
      },
      {
        city: 'Rotterdam',
        slug: 'rotterdam',
        country: 'Netherlands',
        venue_count: 29,
        today_count: 33,
        tomorrow_count: 15,
        next_week_count: 37,
        upcoming_count: 311,
        json_url: '/rotterdam.json',
        ics_url: '/rotterdam.ics',
      },
    ];

    expect(formatCountryPreview(sampleCities)).toBe('Amsterdam, Utrecht and 1 more');
    const groups = groupCitiesByCountry(sampleCities);
    expect(groups).toHaveLength(1);
    expect(groups[0]!.cities.map((c) => c.city)).toEqual(['Amsterdam', 'Rotterdam', 'Utrecht']);
    expect(groups[0]!.upcomingCount).toBe(2326);
    expect(formatCountryWithArticle('Netherlands')).toBe('the Netherlands');
    expect(formatCountryWithArticle('Germany')).toBe('Germany');
  });
});
