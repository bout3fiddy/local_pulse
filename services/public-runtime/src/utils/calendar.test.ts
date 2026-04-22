import { describe, expect, it } from 'vitest';
import type { CalendarEventData } from './calendar';
import {
  buildCalendarEventData,
  buildIcsContent,
  buildYahooCalendarUrl,
  normalizeCalendarDateTimeInput,
} from './calendar';

function extractLine(content: string, prefix: string): string | undefined {
  return content.split('\r\n').find((line) => line.startsWith(prefix));
}

const BASE_EVENT: CalendarEventData = {
  title: 'Night Session',
  startDate: new Date('2026-03-20T19:00:00.000Z'),
  endDate: new Date('2026-03-20T22:00:00.000Z'),
  isAllDay: false,
  location: 'Amsterdam',
  description: 'Live set',
  url: 'https://localpulse.nl/events/amsterdam/e/night-session--poster-1/',
};

describe('buildIcsContent', () => {
  it('uses a stable UID derived from the event URL', () => {
    const firstUid = extractLine(buildIcsContent(BASE_EVENT), 'UID:');
    const secondUid = extractLine(buildIcsContent(BASE_EVENT), 'UID:');

    expect(firstUid).toBe('UID:events-amsterdam-e-night-session--poster-1@localpulse.nl');
    expect(secondUid).toBe(firstUid);
  });

  it('changes the UID when the event URL changes', () => {
    const firstUid = extractLine(buildIcsContent(BASE_EVENT), 'UID:');
    const secondUid = extractLine(
      buildIcsContent({
        ...BASE_EVENT,
        url: 'https://localpulse.nl/events/utrecht/e/night-session--poster-2/',
      }),
      'UID:',
    );

    expect(secondUid).toBe('UID:events-utrecht-e-night-session--poster-2@localpulse.nl');
    expect(secondUid).not.toBe(firstUid);
  });

  it('folds multibyte UTF-8 summary lines within 75 octets', () => {
    const content = buildIcsContent({
      ...BASE_EVENT,
      title: `Late Night ${'é'.repeat(40)}`,
    });
    const lines = content.split('\r\n');
    const summaryStart = lines.findIndex((line) => line.startsWith('SUMMARY:'));
    const summaryLines: string[] = [];

    for (let index = summaryStart; index >= 0 && index < lines.length; index += 1) {
      const line = lines[index];
      if (index > summaryStart && !line.startsWith(' ')) break;
      summaryLines.push(line);
    }

    expect(summaryLines.length).toBeGreaterThan(1);
    for (const line of summaryLines) {
      expect(new TextEncoder().encode(line).length).toBeLessThanOrEqual(75);
    }
  });

  it('escapes carriage returns in ICS text fields', () => {
    const description = 'Line 1\rATTACH:https://example.com/evil.ics';
    const content = buildIcsContent({
      ...BASE_EVENT,
      description,
    });

    expect(extractLine(content, 'DESCRIPTION:')).toBe(
      'DESCRIPTION:Line 1\\nATTACH:https://example.com/evil.ics',
    );
    expect(content).not.toContain('\rATTACH:https://example.com/evil.ics');
  });
});

describe('buildYahooCalendarUrl', () => {
  it('uses allday=1 without dur for all-day events', () => {
    const url = new URL(
      buildYahooCalendarUrl({
        ...BASE_EVENT,
        startDate: new Date('2026-03-20T00:00:00.000Z'),
        endDate: new Date('2026-03-21T00:00:00.000Z'),
        isAllDay: true,
      }),
    );

    expect(url.searchParams.get('st')).toBe('20260320');
    expect(url.searchParams.get('et')).toBe('20260321');
    expect(url.searchParams.get('allday')).toBe('1');
    expect(url.searchParams.has('dur')).toBe(false);
  });

  // WP-04 regression: non-CET user sees Amsterdam wall-clock.
  //
  // The event starts at 22:00 Europe/Amsterdam on a summer date
  // (=20:00 UTC because of CEST/+02:00). The UTC instant in the Date is
  // the same regardless of where the browser runs, but Yahoo interprets
  // `st=` as floating/local unless an explicit offset is appended.
  //
  // Before this fix `formatDateTimeYahoo` stripped the `Z` and emitted
  // the UTC components with no offset — a New York viewer saw the event
  // at 20:00 local instead of the correct 22:00 Amsterdam time. The
  // rewritten helper projects through `getZonedDate` and appends `+0200`
  // (or `+0100` in winter) so the wall-clock is always the venue's.
  it('emits the venue-local wall-clock and an explicit CEST offset for a summer event', () => {
    // 22:00 Amsterdam on 2026-06-21 (CEST / +02:00) = 20:00 UTC.
    const startDate = new Date('2026-06-21T20:00:00.000Z');
    const url = new URL(
      buildYahooCalendarUrl({
        ...BASE_EVENT,
        startDate,
        endDate: new Date(startDate.getTime() + 3 * 60 * 60 * 1000),
      }),
    );

    // The `st` param MUST encode the Amsterdam wall-clock (22:00) with
    // an explicit `+0200` suffix — not UTC (20:00) and not naive.
    expect(url.searchParams.get('st')).toBe('20260621T220000+0200');
    // Sanity: duration unchanged, provider URL intact.
    expect(url.searchParams.get('dur')).toBe('0300');
  });

  it('emits a +0100 (CET) offset for a winter event', () => {
    // 22:00 Amsterdam on 2026-01-15 (CET / +01:00) = 21:00 UTC.
    const startDate = new Date('2026-01-15T21:00:00.000Z');
    const url = new URL(
      buildYahooCalendarUrl({
        ...BASE_EVENT,
        startDate,
        endDate: new Date(startDate.getTime() + 2 * 60 * 60 * 1000),
      }),
    );
    expect(url.searchParams.get('st')).toBe('20260115T220000+0100');
    expect(url.searchParams.get('dur')).toBe('0200');
  });
});

describe('normalizeCalendarDateTimeInput', () => {
  it('treats bare timed datetimes as UTC', () => {
    expect(normalizeCalendarDateTimeInput('2026-03-20T19:00:00')).toBe('2026-03-20T19:00:00Z');
  });

  it('preserves explicit UTC datetimes', () => {
    expect(normalizeCalendarDateTimeInput('2026-03-20T19:00:00Z')).toBe('2026-03-20T19:00:00Z');
  });

  it('preserves explicit offset datetimes', () => {
    expect(normalizeCalendarDateTimeInput('2026-03-20T19:00:00+01:00')).toBe('2026-03-20T19:00:00+01:00');
  });
});

describe('buildCalendarEventData', () => {
  it('builds location from venue name and city', () => {
    const data = buildCalendarEventData(
      {
        poster_id: 'poster-1',
        title: 'Night Session',
        event_datetime: '2026-03-20T19:00:00+01:00',
        event_datetimes: null,
        venue_name: 'Paradiso',
        venue_city: 'Amsterdam',
        performers: [],
      } as never,
      {
        event: { description: null },
      } as never,
    );

    expect(data.location).toBe('Paradiso, Amsterdam');
  });

  it('uses event_datetime_ranges[0].stop as the end time when available', () => {
    const data = buildCalendarEventData(
      {
        poster_id: 'poster-2',
        title: 'Club Night',
        event_datetime: '2026-05-23T23:00:00Z',
        event_datetimes: ['2026-05-23T23:00:00Z'],
        venue_name: 'Shelter',
        venue_city: 'Amsterdam',
        performers: [],
      } as never,
      {
        event: {
          description: null,
          event_datetime_ranges: [
            { start: '2026-05-23T23:00:00Z', stop: '2026-05-24T06:00:00Z' },
          ],
        },
      } as never,
    );

    expect(data.endDate.toISOString()).toBe('2026-05-24T06:00:00.000Z');
    expect(data.isAllDay).toBe(false);
  });

  it('falls back to default duration when no stop is provided', () => {
    const data = buildCalendarEventData(
      {
        poster_id: 'poster-3',
        title: 'Talk',
        event_datetime: '2026-03-20T19:00:00Z',
        event_datetimes: ['2026-03-20T19:00:00Z'],
        venue_name: 'Hall',
        venue_city: 'Rotterdam',
        performers: [],
      } as never,
      {
        event: { description: null, event_datetime_ranges: null },
      } as never,
    );

    // 3-hour default
    expect(data.endDate.getTime() - data.startDate.getTime()).toBe(3 * 60 * 60 * 1000);
  });
});
