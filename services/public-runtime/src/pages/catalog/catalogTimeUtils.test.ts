import { describe, expect, it } from 'vitest';
import { buildEventSummary } from '@/test-utils/events';
import type { CatalogCity } from '@/lib/api/catalog';
import {
  addDaysToKey,
  bucketTodayEvents,
  buildCalendarMonthGrid,
  buildLaterMonthCounts,
  chunkIntoRows,
  clampPosterRatio,
  formatCount,
  formatCountryPreview,
  formatCountryWithArticle,
  formatEventRowPrice,
  formatLongDayHeading,
  formatShortDayHeading,
  formatSlugAsName,
  formatVenueLine,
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
      text: '€18.50',
      muted: false,
    });
    expect(
      formatEventRowPrice({ min: 10, max: 20, currency: 'EUR', free: false, price_unknown: false }),
    ).toEqual({
      text: '€10 to €20',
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

describe('catalogTimeUtils display helpers', () => {
  it('pluralizes counts', () => {
    expect(formatCount(1, 'venue')).toBe('1 venue');
    expect(formatCount(0, 'event')).toBe('0 events');
    expect(formatCount(1286, 'event')).toBe('1,286 events');
    expect(formatCount(1, 'city', 'cities')).toBe('1 city');
    expect(formatCount(12, 'city', 'cities')).toBe('12 cities');
  });

  it('does not repeat the city when the venue name already ends with it', () => {
    expect(formatVenueLine('Paradiso', 'Amsterdam')).toBe('Paradiso, Amsterdam');
    expect(formatVenueLine('Comedy Café Amsterdam', 'Amsterdam')).toBe('Comedy Café Amsterdam');
    expect(formatVenueLine('Nieuwamsterdam', 'Amsterdam')).toBe('Nieuwamsterdam, Amsterdam');
    expect(formatVenueLine(null, 'Amsterdam')).toBe('Amsterdam');
    expect(formatVenueLine('Paradiso', null)).toBe('Paradiso');
    expect(formatVenueLine(null, null)).toBe('');
  });

  it('turns a city slug into a readable name', () => {
    expect(formatSlugAsName('den-haag')).toBe('Den Haag');
  });

  it('keeps ordinary poster ratios and clamps extreme ones', () => {
    expect(clampPosterRatio(1600, 900)).toBeCloseTo(16 / 9);
    expect(clampPosterRatio(800, 1000)).toBeCloseTo(0.8);
    expect(clampPosterRatio(4000, 1000)).toBe(2);
    expect(clampPosterRatio(300, 1000)).toBe(0.7);
    expect(clampPosterRatio(0, 0)).toBeNull();
  });

  it('chunks posters into rows and leaves the remainder in a short last row', () => {
    expect(chunkIntoRows([1, 2, 3, 4, 5], 4)).toEqual([[1, 2, 3, 4], [5]]);
    expect(chunkIntoRows([], 4)).toEqual([]);
  });
});
