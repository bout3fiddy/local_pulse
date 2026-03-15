import { describe, expect, it } from 'vitest';
import { formatEventTimeRange, hasSourceMidnightTime } from './eventPageTime';

describe('hasSourceMidnightTime', () => {
  it('detects midnight when the source string carries an explicit offset', () => {
    expect(hasSourceMidnightTime('2024-06-16T00:00:00+02:00')).toBe(true);
  });

  it('does not treat non-midnight source times as midnight', () => {
    expect(hasSourceMidnightTime('2024-06-15T22:00:00Z')).toBe(false);
  });
});

describe('formatEventTimeRange', () => {
  it('suppresses midnight source times', () => {
    expect(formatEventTimeRange('2024-06-16T00:00:00+02:00')).toBeNull();
  });

  it('keeps non-midnight source times visible', () => {
    expect(formatEventTimeRange('2024-06-15T22:00:00Z')).toBeTruthy();
  });
});
