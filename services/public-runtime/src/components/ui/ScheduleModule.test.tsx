import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import ScheduleModule from './ScheduleModule';

describe('ScheduleModule', () => {
  it('renders TBA when no ranges and no fallbacks are provided', () => {
    const { container } = render(() => (
      <ScheduleModule ranges={null} datetimeFallback={null} datetimesFallback={null} />
    ));
    expect(container.querySelector('.schedule-module-tba')?.textContent).toBe(
      'Date to be announced',
    );
  });

  it('renders a single date for a one-off event with a non-midnight time', () => {
    const { container } = render(() => (
      <ScheduleModule ranges={[{ start: '2026-05-21T22:00:00Z' }]} />
    ));
    expect(container.querySelector('.schedule-module-date')?.textContent).toContain('May 21');
    expect(container.querySelector('.schedule-module-time')?.textContent).toMatch(/\d{1,2}:\d{2}/);
    expect(container.querySelector('.schedule-module-time-strip')).toBeNull();
  });

  it('renders the START/END strip for a single range with a stop', () => {
    const { container } = render(() => (
      <ScheduleModule
        ranges={[{ start: '2026-05-23T23:00:00Z', stop: '2026-05-24T06:00:00Z' }]}
      />
    ));
    const strip = container.querySelector('.schedule-module-time-strip');
    expect(strip).not.toBeNull();
    const cells = container.querySelectorAll('.schedule-module-time-value');
    expect(cells.length).toBe(2);
    expect(cells[0]?.textContent).toBe('23:00');
    expect(cells[1]?.textContent).toContain('06:00');
    expect(container.querySelector('.schedule-module-time-overflow')?.textContent).toContain('+1d');
  });

  it('renders a multi-day list with a day-count chip for consecutive days', () => {
    const { container } = render(() => (
      <ScheduleModule
        ranges={[
          { start: '2026-06-14T22:00:00Z', stop: '2026-06-15T05:00:00Z' },
          { start: '2026-06-15T21:00:00Z', stop: '2026-06-16T03:00:00Z' },
        ]}
      />
    ));
    expect(container.querySelector('.schedule-module-chip')?.textContent).toBe('2 days');
    const rows = container.querySelectorAll('.schedule-module-list-row');
    expect(rows.length).toBe(2);
    expect(rows[0]?.querySelector('.schedule-module-list-label')?.textContent).toContain('Day 1');
    expect(rows[1]?.querySelector('.schedule-module-list-label')?.textContent).toContain('Day 2');
  });

  it('renders a cluster with a "Next up" highlight for non-consecutive series', () => {
    const now = new Date('2026-04-13T12:00:00Z');
    const { container } = render(() => (
      <ScheduleModule
        ranges={[
          { start: '2026-04-15T19:00:00Z', stop: '2026-04-15T20:30:00Z' },
          { start: '2026-04-29T19:00:00Z', stop: '2026-04-29T20:30:00Z' },
          { start: '2026-05-13T19:00:00Z', stop: '2026-05-13T20:30:00Z' },
        ]}
        now={now}
      />
    ));
    expect(container.querySelector('.schedule-module-heading')?.textContent).toContain(
      'Series · 3 dates',
    );
    expect(
      container.querySelector('.schedule-module-chip--accent')?.textContent,
    ).toMatch(/Next/);
    const nextRow = container.querySelector('.schedule-module-list-row--next');
    expect(nextRow).not.toBeNull();
    expect(nextRow?.querySelector('.schedule-module-list-relative')?.textContent).toContain(
      'Next up',
    );
  });

  it('falls back to datetime + datetimes when ranges are null (legacy events)', () => {
    const { container } = render(() => (
      <ScheduleModule
        ranges={null}
        datetimeFallback="2026-05-21T22:00:00Z"
        datetimesFallback={['2026-05-21T22:00:00Z']}
      />
    ));
    expect(container.querySelector('.schedule-module-tba')).toBeNull();
    expect(container.querySelector('.schedule-module-date')?.textContent).toContain('May 21');
  });
});
