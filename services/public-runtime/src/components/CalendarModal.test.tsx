import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { JSX } from 'solid-js';
import CalendarModal from './CalendarModal';
import type { EventSummary } from '@/types/event';

const { buildCalendarEventData, openCalendar } = vi.hoisted(() => ({
  buildCalendarEventData: vi.fn(() => ({ start: '2026-01-15T20:00:00Z' })),
  openCalendar: vi.fn(),
}));

vi.mock('@/components/ui', () => ({
  MODAL_SURFACE_MD_WARM: 'modal-surface-md modal-surface--warm',
  ModalHeader: (props: { title: string; onClose: () => void }) => (
    <div class="flex items-center justify-between mb-4">
      <h2>{props.title}</h2>
      <button type="button" onClick={props.onClose} aria-label="Close" />
    </div>
  ),
  ModalShell: (props: {
    open: boolean;
    children: JSX.Element;
    contentClass?: string;
  }) => (
    <div
      data-testid="modal-shell"
      data-open={props.open}
      data-content-class={props.contentClass}
    >
      {props.children}
    </div>
  ),
}));

vi.mock('@/utils/calendar', () => ({
  buildCalendarEventData,
  openCalendar,
}));

const mockEvent: EventSummary = {
  poster_id: 'test-123',
  title: 'Test Event',
  schedule: null,
  event_datetime: '2026-01-15T20:00:00Z',
  event_datetimes: null,
  location: 'Test Venue',
  venue_name: 'Test Venue',
  venue_city: 'Amsterdam',
  venue_maps_url: null,
  performers: ['Artist 1'],
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: 'concert',
  poster_url: 'https://example.com/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

describe('CalendarModal', () => {
  it('uses the shared warm modal surface', () => {
    render(() => (
      <CalendarModal open={true} onOpenChange={vi.fn()} event={mockEvent} />
    ));

    expect(screen.getByTestId('modal-shell')).toHaveAttribute(
      'data-content-class',
      'modal-surface-md modal-surface--warm',
    );
  });

  it('opens the selected calendar provider and closes the modal', () => {
    const onOpenChange = vi.fn();
    render(() => (
      <CalendarModal open={true} onOpenChange={onOpenChange} event={mockEvent} />
    ));

    fireEvent.click(screen.getByRole('button', { name: 'Google' }));

    expect(buildCalendarEventData).toHaveBeenCalledWith(mockEvent, undefined);
    expect(openCalendar).toHaveBeenCalledWith('google', { start: '2026-01-15T20:00:00Z' });
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
