export type CalendarOptionId = 'google' | 'apple' | 'outlook' | 'yahoo';

export interface CalendarOptionContent {
  id: CalendarOptionId;
  label: string;
}

export const CALENDAR_MODAL_COPY = {
  title: 'Add to Calendar',
} as const;

export const CALENDAR_OPTIONS: readonly CalendarOptionContent[] = [
  { id: 'google', label: 'Google' },
  { id: 'apple', label: 'Apple' },
  { id: 'outlook', label: 'Outlook' },
  { id: 'yahoo', label: 'Yahoo' },
] as const;
