import { render } from '@solidjs/testing-library';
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

  it('renders a single uniform 2-day run unconditionally (no toggle needed)', () => {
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
    expect(rows[0].querySelector('.schedule-rows-label')?.textContent).toContain('Fri 18 – Sat 19');
  });

  it('renders nothing when expanded=false for 2+ row schedules', () => {
    const { container } = render(() => (
      <ScheduleRows
        expanded={false}
        ranges={[
          { start: '2026-12-09T13:00:00Z', stop: '2026-12-10T01:00:00Z' },
          { start: '2026-12-10T13:00:00Z', stop: '2026-12-11T01:00:00Z' },
          { start: '2026-12-11T13:00:00Z', stop: '2026-12-12T01:00:00Z' },
          { start: '2026-12-12T13:00:00Z', stop: '2026-12-13T01:00:00Z' },
          { start: '2026-12-13T11:00:00Z', stop: '2026-12-13T22:00:00Z' },
        ]}
      />
    ));
    expect(container.querySelector('.schedule-rows')).toBeNull();
  });

  it('renders all rows when expanded=true for 2+ row schedules', () => {
    const { container } = render(() => (
      <ScheduleRows
        expanded={true}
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
    expect(rows[0].querySelector('.schedule-rows-label')?.textContent).toContain('Wed 9 – Sat 12');
    expect(rows[1].querySelector('.schedule-rows-label')?.textContent).toContain('Sun 13');
  });

  it('cluster rows include Next up and +N weeks chips when expanded', () => {
    const now = new Date('2026-12-01T00:00:00Z');
    const { container } = render(() => (
      <ScheduleRows
        expanded={true}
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
});
