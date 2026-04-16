import { render } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import EventPageDateRow from './EventPageDateRow';

describe('EventPageDateRow', () => {
  function mount(isEditing: boolean) {
    const [editing] = createSignal(isEditing);
    const onOpenCalendar = vi.fn();
    const onChangeRanges = vi.fn();
    const r = render(() => (
      <EventPageDateRow
        isEditing={editing}
        datetime={() => '2026-04-20T20:00:00Z'}
        datetimes={() => null}
        effectiveDatetime={() => '2026-04-20T20:00:00Z'}
        effectiveDatetimes={() => null}
        effectiveRanges={() => [{ start: '2026-04-20T20:00:00Z' }]}
        onOpenCalendar={onOpenCalendar}
        onChangeRanges={onChangeRanges}
      />
    ));
    return { ...r, onOpenCalendar, onChangeRanges };
  }

  it('renders the view-mode date badge + schedule summary when not editing', () => {
    const { container } = mount(false);
    expect(container.querySelector('.event-page-date-badge')).not.toBeNull();
    expect(container.querySelector('.event-page-datetime-text')).not.toBeNull();
  });

  it('renders the range editor when editing', () => {
    const { container } = mount(true);
    // view-mode text is hidden in edit
    expect(container.querySelector('.event-page-datetime-text')).toBeNull();
    expect(container.querySelector('.event-page-date-badge')).not.toBeNull();
  });
});
