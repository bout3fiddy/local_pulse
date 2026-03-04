import type { CalendarEventPayload } from './types';

/**
 * Formats a UTC ISO string to Google Calendar's compact format.
 * Google uses YYYYMMDDTHHMMSSZ for timed events, YYYYMMDD for all-day.
 */
function toGoogleDateFormat(isoString: string, allDay: boolean): string {
  const d = new Date(isoString);
  if (allDay) {
    const y = d.getUTCFullYear();
    const m = String(d.getUTCMonth() + 1).padStart(2, '0');
    const day = String(d.getUTCDate()).padStart(2, '0');
    return `${y}${m}${day}`;
  }
  return isoString.replace(/[-:]/g, '').replace(/\.\d{3}/, '');
}

export function buildGoogleCalendarUrl(payload: CalendarEventPayload): string {
  const startFormatted = toGoogleDateFormat(payload.start, payload.isAllDay);
  const endFormatted = payload.end
    ? toGoogleDateFormat(payload.end, payload.isAllDay)
    : startFormatted;
  const dates = `${startFormatted}/${endFormatted}`;

  const params = new URLSearchParams({
    action: 'TEMPLATE',
    text: payload.title,
    dates,
  });

  if (payload.location) params.set('location', payload.location);
  if (payload.description) params.set('details', payload.description);

  return `https://calendar.google.com/calendar/render?${params.toString()}`;
}

export function buildOutlookCalendarUrl(payload: CalendarEventPayload): string {
  const params = new URLSearchParams({
    rru: 'addevent',
    subject: payload.title,
    startdt: payload.start,
  });

  if (payload.end) params.set('enddt', payload.end);
  if (payload.isAllDay) params.set('allday', 'true');
  if (payload.location) params.set('location', payload.location);
  if (payload.description) params.set('body', payload.description);

  return `https://outlook.live.com/calendar/0/action/compose?${params.toString()}`;
}
