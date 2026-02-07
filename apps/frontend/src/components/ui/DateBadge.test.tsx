import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import DateBadge from './DateBadge';

describe('DateBadge', () => {
  it('renders a single month header bar for multi-date ranges across months (no visual gap)', () => {
    const { container } = render(() => (
      <DateBadge
        datetime={null}
        datetimes={['2025-03-15T20:00:00Z', '2025-04-01T20:00:00Z']}
      />
    ));

    expect(container.querySelector('.has-multiple-dates')).not.toBeNull();
    expect(container.querySelector('.date-badge--same-month')).toBeNull();

    // One full-width red month header containing both month labels.
    expect(container.querySelectorAll('.date-badge-month')).toHaveLength(1);
    expect(container.querySelectorAll('.date-badge-month-label')).toHaveLength(2);
    expect(container.querySelector('.date-badge-month-row')?.textContent).toContain('MAR');
    expect(container.querySelector('.date-badge-month-row')?.textContent).toContain('APR');

    // Day range renders as a single row.
    expect(container.querySelector('.date-badge-day-range--split')).not.toBeNull();
  });

  it('uses a single month header for same-month ranges', () => {
    const { container } = render(() => (
      <DateBadge
        datetime={null}
        datetimes={['2025-03-01T20:00:00Z', '2025-03-12T20:00:00Z']}
      />
    ));

    expect(container.querySelector('.date-badge--same-month')).not.toBeNull();
    expect(container.querySelector('.date-badge-day-range')).not.toBeNull();
    expect(container.querySelectorAll('.date-badge-month')).toHaveLength(1);
  });
});
