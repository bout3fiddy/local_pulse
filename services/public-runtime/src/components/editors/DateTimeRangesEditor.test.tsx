import { render, fireEvent } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import DateTimeRangesEditor from './DateTimeRangesEditor';
import type { EventDateRange } from '@localpulse/api-contracts';

function setup(initial: EventDateRange[], maxRanges?: number) {
  const [ranges, setRanges] = createSignal<EventDateRange[]>(initial);
  const onChange = vi.fn((next: EventDateRange[]) => setRanges(next));
  const result = render(() => (
    <DateTimeRangesEditor ranges={ranges} onChange={onChange} maxRanges={maxRanges} />
  ));
  return { ...result, ranges, onChange };
}

describe('DateTimeRangesEditor', () => {
  it('renders one row per range', () => {
    const { container } = setup([
      { start: '2026-06-14T22:00' },
      { start: '2026-06-15T22:00' },
    ]);
    expect(container.querySelectorAll('.event-page-datetime-range-row').length).toBe(2);
  });

  it('hides the remove button when only one row exists', () => {
    const { container } = setup([{ start: '2026-06-14T22:00' }]);
    expect(container.querySelector('.event-page-datetime-remove-range')).toBeNull();
  });

  it('shows the remove button on each row when more than one exists', () => {
    const { container } = setup([
      { start: '2026-06-14T22:00' },
      { start: '2026-06-15T22:00' },
    ]);
    expect(container.querySelectorAll('.event-page-datetime-remove-range').length).toBe(2);
  });

  it('appends a new range when "Add another date" is clicked', () => {
    const { container, onChange } = setup([{ start: '2026-06-14T22:00' }]);
    const addBtn = container.querySelector(
      '.event-page-datetime-add-range',
    ) as HTMLButtonElement;
    expect(addBtn).not.toBeNull();
    fireEvent.click(addBtn);
    expect(onChange).toHaveBeenCalled();
    const emitted = onChange.mock.calls[0][0];
    expect(emitted.length).toBe(2);
    expect(emitted[1].start).toBe('2026-06-14T22:00');
  });

  it('disables the add button when maxRanges is reached', () => {
    const { container } = setup(
      [{ start: '2026-06-14T22:00' }, { start: '2026-06-15T22:00' }],
      2,
    );
    const addBtn = container.querySelector(
      '.event-page-datetime-add-range',
    ) as HTMLButtonElement;
    expect(addBtn.disabled).toBe(true);
  });

  it('removes a row via the remove button', () => {
    const { container, onChange } = setup([
      { start: '2026-06-14T22:00' },
      { start: '2026-06-15T22:00' },
    ]);
    const removeBtns = container.querySelectorAll(
      '.event-page-datetime-remove-range',
    );
    fireEvent.click(removeBtns[0] as HTMLButtonElement);
    const emitted = onChange.mock.calls[0][0];
    expect(emitted.length).toBe(1);
    expect(emitted[0].start).toBe('2026-06-15T22:00');
  });
});
