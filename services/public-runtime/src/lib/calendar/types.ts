export interface CalendarEventPayload {
  title: string;
  start: string;
  end: string | null;
  location: string | null;
  description: string | null;
  isAllDay: boolean;
}

export type CalendarProvider = 'google' | 'outlook' | 'ics';
