import { describe, expect, it } from 'vitest';
import type { CalendarEventData } from './calendar';
import { buildIcsContent, normalizeCalendarDateTimeInput } from './calendar';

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
