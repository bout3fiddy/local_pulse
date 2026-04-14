import { render, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import ScheduleRows from './ScheduleRows';

describe('ScheduleRows', () => {
  it('renders nothing for TBA', () => {
    const { container } = render(() => <ScheduleRows ranges={null} />);
    expect(container.querySelector('.schedule-rows')).toBeNull();
  });

  it('renders nothing for single-date events', () => {
    const { container } = render(() => (
      <ScheduleRows ranges={[{ start: '2026-12-05T20:00:00Z' }]} />
    ));
    expect(container.querySelector('.schedule-rows')).toBeNull();
  });

  it('renders nothing for time-range events', () => {
    const { container } = render(() => (
      <ScheduleRows
        ranges={[{ start: '2026-12-12T22:00:00Z', stop: '2026-12-13T05:00:00Z' }]}
      />
    ));
    expect(container.querySelector('.schedule-rows')).toBeNull();
  });

  it('collapses a uniform 2-day run into a single weekday-range row', () => {
    const { container } = render(() => (
      <ScheduleRows
        ranges={[
          { start: '2026-12-18T13:00:00Z', stop: '2026-12-19T01:00:00Z' },
          { start: '2026-12-19T13:00:00Z', stop: '2026-12-20T01:00:00Z' },
        ]}
      />
    ));
    const rows = container.querySelectorAll('.schedule-rows-row');
    expect(rows).toHaveLength(1);
    expect(rows[0].querySelector('.schedule-rows-label')?.textContent).toContain('Fri – Sat');
    expect(container.querySelector('.schedule-rows-show-more')).toBeNull();
  });

  it('renders two rows for uniform + single festival', () => {
    const { container } = render(() => (
      <ScheduleRows
        ranges={[
          { start: '2026-12-09T13:00:00Z', stop: '2026-12-10T01:00:00Z' },
          { start: '2026-12-10T13:00:00Z', stop: '2026-12-11T01:00:00Z' },
          { start: '2026-12-11T13:00:00Z', stop: '2026-12-12T01:00:00Z' },
          { start: '2026-12-12T13:00:00Z', stop: '2026-12-13T01:00:00Z' },
          { start: '2026-12-13T11:00:00Z', stop: '2026-12-13T22:00:00Z' },
        ]}
      />
    ));
    const rows = container.querySelectorAll('.schedule-rows-row');
    expect(rows).toHaveLength(2);
    expect(rows[0].querySelector('.schedule-rows-label')?.textContent).toContain('Wed – Sat');
    expect(rows[1].querySelector('.schedule-rows-label')?.textContent).toContain('Sun 13');
    expect(container.querySelector('.schedule-rows-show-more')).toBeNull();
  });

  it('cluster collapses to 2 rows and toggles via show-more', () => {
    const now = new Date('2026-12-01T00:00:00Z');
    const { container } = render(() => (
      <ScheduleRows
        now={now}
        ranges={[
          { start: '2026-12-02T19:00:00Z', stop: '2026-12-02T20:30:00Z' },
          { start: '2026-12-16T19:00:00Z', stop: '2026-12-16T20:30:00Z' },
          { start: '2026-12-30T19:00:00Z', stop: '2026-12-30T20:30:00Z' },
        ]}
      />
    ));
    // Collapsed: 2 visible + show more
    expect(container.querySelectorAll('.schedule-rows-row')).toHaveLength(2);
    const button = container.querySelector('.schedule-rows-show-more') as HTMLButtonElement;
    expect(button).not.toBeNull();
    expect(button.textContent).toContain('Show 1 more date');

    // Expand
    fireEvent.click(button);
    expect(container.querySelectorAll('.schedule-rows-row')).toHaveLength(3);
    expect(container.querySelector('.schedule-rows-show-more')?.textContent).toContain('Hide dates');
  });

  it('cluster labels the first future row Next up and offsets subsequent rows', () => {
    const now = new Date('2026-12-01T00:00:00Z');
    const { container } = render(() => (
      <ScheduleRows
        now={now}
        ranges={[
          { start: '2026-12-02T19:00:00Z', stop: '2026-12-02T20:30:00Z' },
          { start: '2026-12-16T19:00:00Z', stop: '2026-12-16T20:30:00Z' },
        ]}
      />
    ));
    const rows = container.querySelectorAll('.schedule-rows-row');
    expect(rows[0].querySelector('.schedule-rows-sub-chip')?.textContent).toBe('Next up');
    expect(rows[1].querySelector('.schedule-rows-sub-chip')?.textContent).toBe('+2 weeks');
  });

  it('renders multi-day with all different time signatures as N separate single rows', () => {
    const { container } = render(() => (
      <ScheduleRows
        ranges={[
          { start: '2026-12-01T10:00:00Z', stop: '2026-12-01T12:00:00Z' },
          { start: '2026-12-02T14:00:00Z', stop: '2026-12-02T16:00:00Z' },
          { start: '2026-12-03T18:00:00Z', stop: '2026-12-03T20:00:00Z' },
        ]}
      />
    ));
    const rows = container.querySelectorAll('.schedule-rows-row');
    expect(rows).toHaveLength(2);
    expect(container.querySelector('.schedule-rows-show-more')?.textContent).toContain('Show 1 more date');
  });
});
