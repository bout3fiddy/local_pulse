import type { JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import CalendarModal from './CalendarModal';
import { buildEventSummary } from '@/test-utils/events';

const { buildCalendarEventData, openCalendar } = vi.hoisted(() => ({
  buildCalendarEventData: vi.fn(() => ({ start: '2026-01-15T20:00:00Z' })),
  openCalendar: vi.fn(),
}));

vi.mock('@/design-system/primitives/ModalShell', () => ({
  default: (props: { open: boolean; contentClass?: string; children: JSX.Element }) => (
    <div data-testid="modal-shell" data-content-class={props.contentClass}>
      {props.open ? props.children : null}
    </div>
  ),
}));

vi.mock('@/design-system/primitives/modalPrimitives', () => ({
  MODAL_SURFACE_MD_WARM: 'modal-surface-md modal-surface--warm',
  ModalHeader: (props: { title: string }) => <div>{props.title}</div>,
}));

vi.mock('@/utils/calendar', () => ({
  buildCalendarEventData,
  openCalendar,
}));

const mockEvent = buildEventSummary({
  venue_name: 'Test Venue',
  venue_city: 'Amsterdam',
  performers: ['Artist 1'],
  event_type: 'concert',
});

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
