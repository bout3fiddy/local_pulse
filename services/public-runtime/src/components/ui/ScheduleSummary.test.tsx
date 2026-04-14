import { render } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import ScheduleSummary from './ScheduleSummary';

describe('ScheduleSummary', () => {
  it('renders TBA when ranges is null or empty', () => {
    const { container } = render(() => <ScheduleSummary ranges={null} />);
    expect(container.querySelector('.schedule-summary')?.textContent).toContain('Date TBA');
  });

  it('renders single shape as weekday + month + day + time', () => {
    const { container } = render(() => (
      <ScheduleSummary ranges={[{ start: '2026-12-05T20:00:00Z' }]} />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('Sat Dec 5');
    expect(text).toMatch(/\d{1,2}:\d{2}/);
  });

  it('renders time-range shape with arrow and +1d marker when overnight', () => {
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[{ start: '2026-12-12T22:00:00Z', stop: '2026-12-13T05:00:00Z' }]}
      />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('Sat Dec 12');
    expect(text).toContain('22:00');
    expect(text).toContain('→');
    expect(text).toContain('05:00');
    expect(text).toContain('+1d');
  });

  it('renders multi-day shape as month-day range + N nights', () => {
    const { container } = render(() => (
      <ScheduleSummary
        ranges={[
          { start: '2026-12-18T13:00:00Z', stop: '2026-12-19T01:00:00Z' },
          { start: '2026-12-19T13:00:00Z', stop: '2026-12-20T01:00:00Z' },
        ]}
      />
    ));
    const text = container.querySelector('.schedule-summary')?.textContent ?? '';
    expect(text).toContain('Dec 18 – 19');
    expect(text).toContain('2 nights');
  });

  it('renders cluster shape as N dates + month-day range', () => {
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
    expect(text).toContain('3 dates');
    expect(text).toContain('Dec 2 – 30');
  });
});
