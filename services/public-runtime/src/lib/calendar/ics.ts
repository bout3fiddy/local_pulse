import type { CalendarEventPayload } from './types';

function toIcsDateFormat(isoString: string, allDay: boolean): string {
  const d = new Date(isoString);
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, '0');
  const day = String(d.getUTCDate()).padStart(2, '0');
  if (allDay) return `${y}${m}${day}`;
  const h = String(d.getUTCHours()).padStart(2, '0');
  const min = String(d.getUTCMinutes()).padStart(2, '0');
  const s = String(d.getUTCSeconds()).padStart(2, '0');
  return `${y}${m}${day}T${h}${min}${s}Z`;
}

function escapeIcsText(text: string): string {
  return text
    .replace(/\\/g, '\\\\')
    .replace(/;/g, '\\;')
    .replace(/,/g, '\\,')
    .replace(/\n/g, '\\n');
}

function generateUid(): string {
  const now = Date.now().toString(36);
  const rand = Math.random().toString(36).slice(2, 10);
  return `${now}-${rand}@localpulse.nl`;
}

export function buildIcsContent(payload: CalendarEventPayload): string {
  const dtStartKey = payload.isAllDay ? 'DTSTART;VALUE=DATE' : 'DTSTART';
  const dtEndKey = payload.isAllDay ? 'DTEND;VALUE=DATE' : 'DTEND';
  const startFormatted = toIcsDateFormat(payload.start, payload.isAllDay);
  const endFormatted = payload.end
    ? toIcsDateFormat(payload.end, payload.isAllDay)
    : startFormatted;

  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//LocalPulse//Event//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'BEGIN:VEVENT',
    `UID:${generateUid()}`,
    `DTSTAMP:${toIcsDateFormat(new Date().toISOString(), false)}`,
    `${dtStartKey}:${startFormatted}`,
    `${dtEndKey}:${endFormatted}`,
    `SUMMARY:${escapeIcsText(payload.title)}`,
  ];

  if (payload.location) {
    lines.push(`LOCATION:${escapeIcsText(payload.location)}`);
  }
  if (payload.description) {
    lines.push(`DESCRIPTION:${escapeIcsText(payload.description)}`);
  }

  lines.push('END:VEVENT', 'END:VCALENDAR');

  return lines.join('\r\n');
}

export function downloadIcsFile(payload: CalendarEventPayload): void {
  const content = buildIcsContent(payload);
  const blob = new Blob([content], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `${payload.title.replace(/[^a-zA-Z0-9]/g, '_').slice(0, 50)}.ics`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}
