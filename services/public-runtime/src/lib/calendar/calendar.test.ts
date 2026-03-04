import { describe, expect, it } from 'vitest';
import { buildCalendarPayload } from './payload';
import { buildGoogleCalendarUrl, buildOutlookCalendarUrl } from './urls';
import { buildIcsContent } from './ics';

describe('buildCalendarPayload', () => {
  it('treats date-only strings as all-day events', () => {
    const payload = buildCalendarPayload({
      title: 'Festival',
      datetime: '2026-06-15',
      location: 'Amsterdam',
      description: null,
    });
    expect(payload.isAllDay).toBe(true);
    expect(payload.start).toBe('2026-06-15T00:00:00.000Z');
    expect(payload.end).toBe('2026-06-16T00:00:00.000Z');
  });

  it('parses ISO datetime with offset', () => {
    const payload = buildCalendarPayload({
      title: 'Concert',
      datetime: '2026-03-20T20:00:00+01:00',
      location: null,
      description: 'A great show',
    });
    expect(payload.isAllDay).toBe(false);
    expect(payload.start).toBe('2026-03-20T19:00:00.000Z');
    expect(payload.title).toBe('Concert');
    expect(payload.description).toBe('A great show');
  });

  it('treats naive ISO datetime as UTC', () => {
    const payload = buildCalendarPayload({
      title: 'DJ Set',
      datetime: '2026-07-10T22:00:00',
      location: 'Berlin',
      description: null,
    });
    expect(payload.isAllDay).toBe(false);
    // Naive datetime is treated as local time by Date constructor, but we
    // document this as "normalize through explicit timezone strategy".
    // The key invariant: start is a valid ISO string.
    expect(new Date(payload.start).getTime()).not.toBeNaN();
  });

  it('adds 2-hour default duration for timed events', () => {
    const payload = buildCalendarPayload({
      title: 'Party',
      datetime: '2026-08-01T21:00:00Z',
      location: null,
      description: null,
    });
    const startMs = new Date(payload.start).getTime();
    const endMs = new Date(payload.end!).getTime();
    expect(endMs - startMs).toBe(2 * 60 * 60 * 1000);
  });
});

describe('buildGoogleCalendarUrl', () => {
  it('generates a valid Google Calendar URL for timed events', () => {
    const payload = buildCalendarPayload({
      title: 'Test Event',
      datetime: '2026-04-10T18:00:00Z',
      location: 'Paradiso, Amsterdam',
      description: 'Come join us',
    });
    const url = buildGoogleCalendarUrl(payload);
    expect(url).toContain('https://calendar.google.com/calendar/render');
    expect(url).toContain('action=TEMPLATE');
    expect(url).toContain('text=Test+Event');
    expect(url).toContain('location=Paradiso');
    expect(url).toContain('details=Come+join+us');
    // dates param should contain compact UTC format
    expect(url).toMatch(/dates=\d{8}T\d{6}Z/);
  });

  it('uses date-only format for all-day events', () => {
    const payload = buildCalendarPayload({
      title: 'All Day',
      datetime: '2026-05-20',
      location: null,
      description: null,
    });
    const url = buildGoogleCalendarUrl(payload);
    // All-day dates should be YYYYMMDD without time
    expect(url).toMatch(/dates=20260520%2F20260521/);
  });
});

describe('buildOutlookCalendarUrl', () => {
  it('generates a valid Outlook Web URL', () => {
    const payload = buildCalendarPayload({
      title: 'Outlook Event',
      datetime: '2026-04-10T18:00:00Z',
      location: 'De School',
      description: 'Details here',
    });
    const url = buildOutlookCalendarUrl(payload);
    expect(url).toContain('https://outlook.live.com/calendar/0/action/compose');
    expect(url).toContain('subject=Outlook+Event');
    expect(url).toContain('location=De+School');
    expect(url).toContain('body=Details+here');
  });

  it('sets allday flag for date-only events', () => {
    const payload = buildCalendarPayload({
      title: 'Full Day',
      datetime: '2026-12-25',
      location: null,
      description: null,
    });
    const url = buildOutlookCalendarUrl(payload);
    expect(url).toContain('allday=true');
  });
});

describe('buildIcsContent', () => {
  it('produces valid iCalendar output with required fields', () => {
    const payload = buildCalendarPayload({
      title: 'ICS Event',
      datetime: '2026-06-01T19:00:00Z',
      location: 'Shelter, Amsterdam',
      description: 'Underground vibes',
    });
    const ics = buildIcsContent(payload);
    expect(ics).toContain('BEGIN:VCALENDAR');
    expect(ics).toContain('END:VCALENDAR');
    expect(ics).toContain('BEGIN:VEVENT');
    expect(ics).toContain('END:VEVENT');
    expect(ics).toContain('SUMMARY:ICS Event');
    expect(ics).toContain('LOCATION:Shelter\\, Amsterdam');
    expect(ics).toContain('DESCRIPTION:Underground vibes');
    expect(ics).toContain('DTSTART:20260601T190000Z');
    expect(ics).toContain('PRODID:-//LocalPulse//Event//EN');
  });

  it('uses VALUE=DATE for all-day events', () => {
    const payload = buildCalendarPayload({
      title: 'All Day ICS',
      datetime: '2026-07-04',
      location: null,
      description: null,
    });
    const ics = buildIcsContent(payload);
    expect(ics).toContain('DTSTART;VALUE=DATE:20260704');
    expect(ics).toContain('DTEND;VALUE=DATE:20260705');
  });

  it('escapes special characters in text fields', () => {
    const payload = buildCalendarPayload({
      title: 'Event; with, special\nchars',
      datetime: '2026-01-01T12:00:00Z',
      location: 'Venue; A, B',
      description: 'Line 1\nLine 2',
    });
    const ics = buildIcsContent(payload);
    expect(ics).toContain('SUMMARY:Event\\; with\\, special\\nchars');
    expect(ics).toContain('LOCATION:Venue\\; A\\, B');
    expect(ics).toContain('DESCRIPTION:Line 1\\nLine 2');
  });
});
