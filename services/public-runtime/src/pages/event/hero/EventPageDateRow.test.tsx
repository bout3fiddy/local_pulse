import { render } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import EventPageDateRow from './EventPageDateRow';

describe('EventPageDateRow', () => {
  it('renders the date badge and schedule summary', () => {
    const onOpenCalendar = vi.fn();
    const { container } = render(() => (
      <EventPageDateRow
        datetime={() => '2026-04-20T20:00:00Z'}
        datetimes={() => null}
        effectiveRanges={() => [{ start: '2026-04-20T20:00:00Z' }]}
        onOpenCalendar={onOpenCalendar}
      />
    ));
    expect(container.querySelector('.event-page-date-badge')).not.toBeNull();
    expect(container.querySelector('.event-page-datetime-text')).not.toBeNull();
  });
});
