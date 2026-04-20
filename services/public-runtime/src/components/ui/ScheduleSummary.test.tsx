import { render, fireEvent } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import ScheduleSummary from './ScheduleSummary';

describe('ScheduleSummary', () => {
  it('renders TBA when ranges is null or empty', () => {
    const { container } = render(() => <ScheduleSummary ranges={null} />);
    expect(container.querySelector('.schedule-summary')?.textContent).toContain('Date TBA');
  });

  it('renders single shape as weekday + full month + day + time', () => {
    const { container } = render(() => (
      <ScheduleSummary ranges={[{ start: '2026-12-05T20:00:00Z' }]} />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('Sat December 5');
    expect(text).toMatch(/\d{1,2}:\d{2}/);
  });

  it('renders time-range shape with arrow and +1d marker when overnight', () => {
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[{ start: '2026-12-12T22:00:00Z', stop: '2026-12-13T05:00:00Z' }]}
      />
    ));
    // 22:00 UTC in December is 23:00 Europe/Amsterdam (CET = UTC+1);
    // 05:00 UTC next day is 06:00 Amsterdam — still crosses midnight locally.
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('Sat December 12');
    expect(text).toContain('23:00');
    expect(text).toContain('→');
    expect(text).toContain('06:00');
    expect(text).toContain('+1d');
  });

  it('renders multi-day shape as full month-day range + (N nights) in brackets', () => {
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[
          { start: '2026-12-18T13:00:00Z', stop: '2026-12-19T01:00:00Z' },
          { start: '2026-12-19T13:00:00Z', stop: '2026-12-20T01:00:00Z' },
        ]}
      />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('December 18 – 19');
    expect(text).toContain('(2 nights)');
  });

  it('renders cluster shape with (N dates) in brackets after the range', () => {
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[
          { start: '2026-12-02T19:00:00Z' },
          { start: '2026-12-16T19:00:00Z' },
          { start: '2026-12-30T19:00:00Z' },
        ]}
      />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('December 2 – 30');
    expect(text).toContain('(3 dates)');
  });

  it('does not render the toggle button for single-row shapes', () => {
    const onToggle = vi.fn();
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[{ start: '2026-12-05T20:00:00Z' }]}
        expanded={false}
        onToggle={onToggle}
      />
    ));
    expect(container.querySelector('.schedule-summary-toggle')).toBeNull();
  });

  it('renders the toggle button and calls onToggle when ranges produce >= 2 rows', () => {
    const [expanded, setExpanded] = createSignal(false);
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[
          { start: '2026-12-02T19:00:00Z' },
          { start: '2026-12-16T19:00:00Z' },
          { start: '2026-12-30T19:00:00Z' },
        ]}
        expanded={expanded()}
        onToggle={() => setExpanded((x) => !x)}
      />
    ));
    const btn = container.querySelector('.schedule-summary-toggle') as HTMLButtonElement;
    expect(btn).not.toBeNull();
    expect(btn.textContent).toBe('Show schedule ↓');
    fireEvent.click(btn);
    expect(container.querySelector('.schedule-summary-toggle')?.textContent).toBe('Hide schedule ↑');
  });

  it('renders same-day-slots as a single weekday header with no range or count', () => {
    const onToggle = vi.fn();
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[
          { start: '2026-05-05T14:00:00Z', stop: '2026-05-05T15:05:00Z' },
          { start: '2026-05-05T18:30:00Z', stop: '2026-05-05T19:35:00Z' },
        ]}
        expanded={false}
        onToggle={onToggle}
      />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('Tue May 5');
    expect(text).not.toContain('–');
    expect(text).not.toContain('(2 dates)');
    expect(text).not.toContain('(1 dates)');
    // Toggle is still rendered because two slot rows exist.
    expect(container.querySelector('.schedule-summary-toggle')).not.toBeNull();
  });

  it('cluster label uses unique-day count, not raw slot count', () => {
    // Two slots on May 5 + one slot on Jun 2 → 2 unique dates, 3 slots.
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[
          { start: '2026-05-05T14:00:00Z' },
          { start: '2026-05-05T18:30:00Z' },
          { start: '2026-06-02T19:00:00Z' },
        ]}
      />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('(2 dates)');
    expect(text).not.toContain('(3 dates)');
  });
});
