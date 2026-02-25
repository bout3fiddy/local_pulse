import { describe, expect, it, vi } from 'vitest';
import {
  calculateNextPosterMediaIndex,
  calculatePosterMediaActiveIndex,
  clearIntervalTimer,
  clearTimeoutTimer,
} from './posterMediaGalleryUtils';

describe('posterMediaGalleryUtils', () => {
  it('calculates a bounded active index from scroll metrics', () => {
    expect(calculatePosterMediaActiveIndex(0, 320, 4)).toBe(0);
    expect(calculatePosterMediaActiveIndex(170, 320, 4)).toBe(1);
    expect(calculatePosterMediaActiveIndex(640, 320, 4)).toBe(2);
    expect(calculatePosterMediaActiveIndex(9999, 320, 4)).toBe(3);
    expect(calculatePosterMediaActiveIndex(320, 0, 4)).toBe(3);
    expect(calculatePosterMediaActiveIndex(320, 320, 0)).toBe(0);
  });

  it('calculates next auto-scroll index with wrap-around', () => {
    expect(calculateNextPosterMediaIndex(0, 3)).toBe(1);
    expect(calculateNextPosterMediaIndex(1, 3)).toBe(2);
    expect(calculateNextPosterMediaIndex(2, 3)).toBe(0);
    expect(calculateNextPosterMediaIndex(0, 1)).toBe(0);
  });

  it('clears timeout and interval timers when set', () => {
    vi.useFakeTimers();
    const clearTimeoutSpy = vi.spyOn(globalThis, 'clearTimeout');
    const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

    const timeoutId = setTimeout(() => undefined, 1000);
    const intervalId = setInterval(() => undefined, 1000);

    expect(clearTimeoutTimer(timeoutId)).toBeNull();
    expect(clearIntervalTimer(intervalId)).toBeNull();
    expect(clearTimeoutTimer(null)).toBeNull();
    expect(clearIntervalTimer(null)).toBeNull();

    expect(clearTimeoutSpy).toHaveBeenCalled();
    expect(clearIntervalSpy).toHaveBeenCalled();

    vi.useRealTimers();
  });
});
