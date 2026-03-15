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
  it('does not duplicate the city when the address already includes it', () => {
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
        performers: [],
        venue: {
          google_places: {
            address: 'Leidseplein 12, 1017 PT Amsterdam',
          },
        },
      } as never,
    );

    expect(data.location).toBe('Paradiso, Leidseplein 12, 1017 PT Amsterdam');
  });
});
