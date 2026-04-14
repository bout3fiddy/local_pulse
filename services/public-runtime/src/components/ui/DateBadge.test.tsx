import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import DateBadge from './DateBadge';

describe('DateBadge', () => {
  it('renders a single primary date for a one-off event (no pip)', () => {
    const { container } = render(() => (
      <DateBadge datetime="2025-03-15T20:00:00Z" datetimes={null} />
    ));

    const month = container.querySelector('.date-badge-month');
    const day = container.querySelector('.date-badge-day');
    expect(month?.textContent).toMatch(/MAR/i);
    expect(day?.textContent).toBe('15');
    expect(container.querySelector('.date-badge-pip')).toBeNull();
  });

  it('always shows the primary date — never morphs into a range — for multi-date events', () => {
    const { container } = render(() => (
      <DateBadge
        datetime={null}
        datetimes={['2025-03-15T20:00:00Z', '2025-04-01T20:00:00Z']}
      />
    ));

    // Single month header + single day number. No range split.
    expect(container.querySelectorAll('.date-badge-month')).toHaveLength(1);
    expect(container.querySelectorAll('.date-badge-day')).toHaveLength(1);
    expect(container.querySelector('.date-badge-month')?.textContent).toMatch(/MAR/i);
    expect(container.querySelector('.date-badge-day')?.textContent).toBe('15');

    // Legacy range classes must not exist anymore.
    expect(container.querySelector('.date-badge-month-row')).toBeNull();
    expect(container.querySelector('.date-badge-day-range')).toBeNull();
    expect(container.querySelector('.date-badge-day-range--split')).toBeNull();
    expect(container.querySelector('.has-multiple-dates')).toBeNull();
    expect(container.querySelector('.date-badge--same-month')).toBeNull();
  });

  it('surfaces a "+N" pip when extra dates exist', () => {
    const { container } = render(() => (
      <DateBadge
        datetime={null}
        datetimes={[
          '2025-03-15T20:00:00Z',
          '2025-03-16T20:00:00Z',
          '2025-03-17T20:00:00Z',
        ]}
      />
    ));

    const pip = container.querySelector('.date-badge-pip');
    expect(pip).not.toBeNull();
    expect(pip?.textContent).toBe('+2');
  });

  it('renders the TBA variant when no dates are provided', () => {
    const { container } = render(() => (
      <DateBadge datetime={null} datetimes={null} showTba />
    ));

    expect(container.querySelector('.date-badge-tba')).not.toBeNull();
    expect(container.querySelector('.date-badge-tba-label')?.textContent).toBe('TBA');
    expect(container.querySelector('.date-badge-pip')).toBeNull();
  });
});
